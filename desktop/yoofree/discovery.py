"""Procura cameras na rede local. Nao autentica nem envia senha.

Duas fontes:
- anuncio Xiongmai/XMEye por broadcast UDP (porta 34569), que devolve nome,
  MAC e numero de serie (formato conforme python-dvr, MIT);
- varredura TCP da sub-rede /24 nas portas de video.
"""

import json
import socket
import struct
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

XM_DISCOVERY_PORT = 34569
DVRIP_PORT = 34567
RTSP_PORT = 554
# 554 = Yoosee/GW; 10554/10555 = O-KAM/VeePai/QC12
RTSP_PORTS = (554, 10554, 10555)
_HEADER = struct.Struct("<BBHIIHHI")
_SEARCH, _REPLY = 1530, 1531


@dataclass
class Device:
    ip: str
    name: str = ""
    mac: str = ""
    serial: str = ""
    dvrip: bool = False
    rtsp: bool = False
    rtsp_port: int = RTSP_PORT
    server: str = ""
    dvrip_port: int = DVRIP_PORT

    @property
    def profile(self):
        # H264DVR e o servidor RTSP da Xiongmai; sem ele, assume Yoosee
        if self.dvrip:
            return "dvrip"
        return "rtsp" if "H264DVR" in self.server else "yoosee"

    @property
    def port(self):
        return self.dvrip_port if self.dvrip else self.rtsp_port


def local_prefix():
    """Primeiros 3 octetos da rede local ("192.168.1."), ou ""."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # UDP: so escolhe a rota, nada e enviado
            ip = s.getsockname()[0]
    except OSError:
        return ""
    return "" if ip.startswith("127.") else ip.rsplit(".", 1)[0] + "."


def _clean(value):
    # texto vindo da rede: so imprimivel e curto
    if not isinstance(value, str):
        return ""
    return "".join(c for c in value if c.isprintable())[:64].strip()


def parse_announcement(data):
    """Resposta do broadcast -> dict com name/mac/serial/port, ou None."""
    if len(data) < _HEADER.size:
        return None
    head, _, _, _, _, _, msg, length = _HEADER.unpack_from(data)
    if head != 0xFF or msg != _REPLY or not 0 < length <= len(data) - _HEADER.size:
        return None
    body = data[_HEADER.size:_HEADER.size + length].rstrip(b"\x00\n")
    try:
        info = json.loads(body.decode("utf-8", "replace"))["NetWork.NetCommon"]
        port = info.get("TCPPort")
        return {
            "name": _clean(info.get("HostName")),
            "mac": _clean(info.get("MAC")),
            "serial": _clean(info.get("SN")),
            "port": port if isinstance(port, int) and 0 < port < 65536 else DVRIP_PORT,
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def broadcast_search(wait=2.0):
    """{ip: anuncio} das cameras Xiongmai que responderem."""
    found = {}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.bind(("", XM_DISCOVERY_PORT))
            s.settimeout(0.3)
            s.sendto(_HEADER.pack(0xFF, 0, 0, 0, 0, 0, _SEARCH, 0),
                     ("255.255.255.255", XM_DISCOVERY_PORT))
            end = time.monotonic() + wait
            while time.monotonic() < end and len(found) < 256:
                try:
                    data, addr = s.recvfrom(4096)
                except socket.timeout:
                    continue
                info = parse_announcement(data)
                if info:
                    found[addr[0]] = info
    except OSError:
        pass  # porta ocupada (iCSee/VMS aberto) ou sem rede: fica a varredura
    return found


def _is_open(ip, port, timeout):
    try:
        with socket.create_connection((ip, port), timeout):
            return True
    except OSError:
        return False


def _rtsp_server(ip, port=RTSP_PORT, timeout=3.0):
    """Cabecalho Server de um DESCRIBE sem credencial."""
    try:
        with socket.create_connection((ip, port), timeout) as s:
            s.settimeout(timeout)
            s.sendall(f"DESCRIBE rtsp://{ip}/ RTSP/1.0\r\nCSeq: 1\r\n\r\n".encode())
            reply = s.recv(2048).decode("latin-1")
    except OSError:
        return ""
    for line in reply.split("\r\n"):
        if line.lower().startswith("server:"):
            return _clean(line.split(":", 1)[1])
    return ""


def probe(ip, timeout=0.8, announcement=None):
    """Device se o IP parece uma camera, senao None."""
    port = announcement["port"] if announcement else DVRIP_PORT
    dvrip = _is_open(ip, port, timeout)
    rtsp_port = 0
    for candidate in RTSP_PORTS:
        if _is_open(ip, candidate, timeout):
            rtsp_port = candidate
            break
    rtsp = bool(rtsp_port)
    if not (dvrip or rtsp or announcement):
        return None
    device = Device(ip=ip, dvrip=dvrip or bool(announcement), rtsp=rtsp,
                    rtsp_port=rtsp_port or RTSP_PORT, dvrip_port=port)
    if announcement:
        device.name = announcement["name"]
        device.mac = announcement["mac"]
        device.serial = announcement["serial"]
    if rtsp:
        device.server = _rtsp_server(ip, rtsp_port)
    return device


def scan(prefix=None, on_progress=None, cancelled=lambda: False):
    """Lista de Device ordenada por IP. Bloqueia por alguns segundos."""
    prefix = prefix or local_prefix()
    if not prefix:
        return []
    with ThreadPoolExecutor(max_workers=64) as pool:
        announced = pool.submit(broadcast_search)
        hosts = [f"{prefix}{i}" for i in range(1, 255)]
        futures = [pool.submit(lambda ip=ip: None if cancelled() else probe(ip)) for ip in hosts]
        devices = {}
        for done, (ip, future) in enumerate(zip(hosts, futures), 1):
            device = future.result()
            if device:
                devices[ip] = device
            if on_progress:
                on_progress(done, len(hosts))
        for ip, info in announced.result().items():
            if cancelled():
                break
            device = probe(ip, announcement=info)
            if device:
                devices[ip] = device
    return sorted(devices.values(), key=lambda d: socket.inet_aton(d.ip))
