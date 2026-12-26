"""Gravacoes do cartao SD pela sessao DVRIP: listar, reproduzir, baixar.

- storage_status(): StorageInfo (1020). Lista vazia ou todas as particoes
  lidas com TotalSpace 0 = sem cartao (NO_SD_CARD); campo ilegivel =
  SD_UNKNOWN (a listagem segue).
- list_records()/list_day(): OPFileQuery (1440), paginas de 64 itens
  reconsultadas a partir do BeginTime do ultimo, com dedupe e tetos.
- Playback: fluxo 4.9.1 do protocolo. Socket de dados novo com claim (1424)
  que leva so o SessionID (sem senha), OPPlayBack (1420) pelo socket
  principal, dados (1422/1426) no socket de dados ate EndFlag=1, pacote vazio
  ou 1423. O socket principal fica livre para keepalive e PTZ.
  PLAY ("Start") alimenta o player no ritmo do relogio; DOWNLOAD
  ("DownloadStart") vem o mais rapido possivel e salva em arquivo.

O nome do arquivo na camera (FileName) e um token opaco: so volta para a
camera; o nome local sai das datas validadas (Record.local_basename()).

Callbacks do Playback rodam na thread "dvrip-play-<nome>" (como o
RtspClient): on_codec(codec) antes do primeiro quadro ("h264"/"hevc"),
on_access_unit(nals, pts_us) com NALs sem start code, on_state(kind, msg),
on_progress(bytes, esperado_ou_None). Nao bloquear neles (DecodeWorker.put
ja nao bloqueia). Chamar pb.stop()/join() antes de session.logout().

Formato dos quadros ("码流帧格式文档", doc/ do python-dvr): 00 00 01 FC (I,
16 bytes de cabecalho), FD (P, 8), FA (audio, 8), F9 (info, 8), FE (imagem,
16); comprimento little-endian. Corpos de OPFileQuery/OPPlayBack e o codec
3 = H.265 portados de OpenIPC/python-dvr, licenca MIT, Copyright (c) 2017
Eliot Kent Woodrich (texto completo da licenca no topo de dvrip.py).
"""

from __future__ import annotations

import os
import struct
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Optional

from .dvrip import (
    FATAL,
    MAX_JSON,
    MSG_DOWNLOAD_DATA,
    MSG_FILE_QUERY,
    MSG_PLAY,
    MSG_PLAY_CLAIM,
    MSG_PLAY_DATA,
    MSG_PLAY_EOF,
    MSG_SYSINFO,
    NO_SD_CARD,
    OFFLINE,
    PERMISSION_DENIED,
    REPLY_TIMEOUT,
    RET_OK,
    UNSUPPORTED,
    DvripError,
    close_socket,
    decode_json,
    int_field,
    net_reason,
    pack_packet,
    read_packet,
    reply_ret,
    ret_text,
)
from .h264 import H264Depacketizer
from .hevc import HevcDepacketizer
from .rtsp import CONNECTING, LIVE

TIME_FMT = "%Y-%m-%d %H:%M:%S"
PAGE_SIZE = 64
MAX_PAGES = 40
MAX_RECORDS = 2000
MAX_RANGE = timedelta(days=31)
MAX_TOKEN = 255

SD_OK = "sd_ok"
SD_UNKNOWN = "sd_unknown"
# NO_SD_CARD vem de dvrip.py

PLAY = "play"
DOWNLOAD = "download"
PLAYBACK_DONE = "playback_done"

MAX_MEDIA_PACKET = 4 * 1024 * 1024
MAX_FRAME = 8 * 1024 * 1024
MAX_DOWNLOAD = 4 * 1024 * 1024 * 1024
DATA_IDLE_TIMEOUT = 15

_FILE_RETS_OK = (100, 110, 111)
_FILE_RETS_EMPTY = (109, 119)
_CODECS = {2: "h264", 3: "hevc"}


# ----------------------------------------------------------------- SD


@dataclass(frozen=True)
class StorageStatus:
    state: str                     # SD_OK, NO_SD_CARD ou SD_UNKNOWN
    total_mb: Optional[int] = None
    free_mb: Optional[int] = None


def storage_status(session):
    reply = session.request(MSG_SYSINFO, {"Name": "StorageInfo"})
    if reply_ret(reply) not in RET_OK:
        return StorageStatus(SD_UNKNOWN)
    disks = reply.get("StorageInfo")
    if not isinstance(disks, list):
        return StorageStatus(SD_UNKNOWN)
    if not disks:
        return StorageStatus(NO_SD_CARD, 0, 0)
    total = free = 0
    for disk in disks[:16]:
        parts = disk.get("Partition") if isinstance(disk, dict) else None
        if not isinstance(parts, list):
            return StorageStatus(SD_UNKNOWN)
        for part in parts[:16]:
            size = int_field(part.get("TotalSpace")) if isinstance(part, dict) else None
            if size is None:
                return StorageStatus(SD_UNKNOWN)  # campo ilegivel: nao afirma "sem cartao"
            total += size
            free += int_field(part.get("RemainSpace")) or 0
    if total == 0:
        return StorageStatus(NO_SD_CARD, 0, 0)
    return StorageStatus(SD_OK, total, free)


# ------------------------------------------------------------- listagem


@dataclass(frozen=True)
class Record:
    begin: datetime
    end: datetime
    channel: int
    size_kb: Optional[int]
    token: str = field(repr=False)  # FileName da camera: so volta para ela

    def local_basename(self):
        return f"dvr_ch{self.channel}_{self.begin:%Y%m%d_%H%M%S}-{self.end:%H%M%S}"


def _parse_time(value):
    if not isinstance(value, str) or len(value) != 19:
        return None
    try:
        return datetime.strptime(value, TIME_FMT)
    except ValueError:
        return None


def _valid_token(value):
    return (
        isinstance(value, str)
        and 0 < len(value) <= MAX_TOKEN
        and all(0x20 <= ord(c) < 0x7F for c in value)
    )


def _parse_record(item, channel):
    if not isinstance(item, dict):
        return None
    token = item.get("FileName")
    begin = _parse_time(item.get("BeginTime"))
    end = _parse_time(item.get("EndTime"))
    if not _valid_token(token) or begin is None or end is None or end < begin:
        return None
    return Record(begin, end, channel, int_field(item.get("FileLength")), token)


def _file_error(ret):
    if ret == 107:
        return DvripError(PERMISSION_DENIED, ret=ret)
    if ret in (502, 605):
        return DvripError(UNSUPPORTED, "A câmera não suporta busca de gravações", ret=ret)
    return DvripError(FATAL, f"Busca de gravações recusada ({ret_text(ret)})", ret=ret)


def list_records(session, begin, end, channel=0, check_storage=True):
    """Gravacoes de video entre begin e end (datetime local da camera).

    Sem cartao (check_storage) -> DvripError(NO_SD_CARD). Sem arquivos -> [].
    """
    if not isinstance(begin, datetime) or not isinstance(end, datetime) or end <= begin:
        raise ValueError("intervalo inválido")
    if end - begin > MAX_RANGE:
        raise ValueError("intervalo maior que 31 dias")
    if check_storage and storage_status(session).state == NO_SD_CARD:
        raise DvripError(NO_SD_CARD)

    found = {}
    cursor = begin
    for _ in range(MAX_PAGES):
        reply = session.request(MSG_FILE_QUERY, {
            "Name": "OPFileQuery",
            "OPFileQuery": {
                "BeginTime": cursor.strftime(TIME_FMT),
                "Channel": int(channel),
                "DriverTypeMask": "0x0000FFFF",
                "EndTime": end.strftime(TIME_FMT),
                "Event": "*",
                "StreamType": "0x00000000",
                "Type": "h264",
            },
        })
        ret = reply_ret(reply)
        if ret in _FILE_RETS_EMPTY:
            break
        if ret not in _FILE_RETS_OK:
            raise _file_error(ret)
        items = reply.get("OPFileQuery")
        if not isinstance(items, list):
            items = reply.get("FileList")
        if not isinstance(items, list):
            break
        last_begin = None
        for item in items[:PAGE_SIZE * 4]:
            rec = _parse_record(item, int(channel))
            if rec is None:
                continue
            found.setdefault(rec.token, rec)
            last_begin = rec.begin if last_begin is None else max(last_begin, rec.begin)
        if len(found) >= MAX_RECORDS:
            break
        if len(items) < PAGE_SIZE or last_begin is None or last_begin <= cursor:
            break
        cursor = last_begin
    return sorted(found.values(), key=lambda r: r.begin)[:MAX_RECORDS]


def list_day(session, day, channel=0, check_storage=True):
    if not isinstance(day, date):
        raise ValueError("dia inválido")
    begin = datetime(day.year, day.month, day.day)
    return list_records(session, begin, begin + timedelta(hours=23, minutes=59, seconds=59),
                        channel, check_storage)


# ------------------------------------------------------- formato de quadro


G711A = "g711a"
DEFAULT_AUDIO_RATE = 8000


class VideoFrame:
    __slots__ = ("codec", "nals", "key", "fps")

    def __init__(self, codec, nals, key, fps):
        self.codec = codec
        self.nals = nals
        self.key = key
        self.fps = fps


class AudioFrame:
    __slots__ = ("codec", "payload", "sample_rate_hz")

    def __init__(self, codec, payload, sample_rate_hz):
        self.codec = codec
        self.payload = payload
        self.sample_rate_hz = sample_rate_hz


def split_annexb(data):
    """NALs (sem start code) de um trecho Annex-B."""
    starts = []
    i = data.find(b"\x00\x00\x01")
    while i != -1:
        starts.append(i + 3)
        i = data.find(b"\x00\x00\x01", i + 3)
    nals = []
    for k, s in enumerate(starts):
        e = starts[k + 1] - 3 if k + 1 < len(starts) else len(data)
        nal = data[s:e].rstrip(b"\x00")
        if nal:
            nals.append(bytes(nal))
    return nals


class FrameParser:
    """Remonta quadros Sofia de um fluxo continuo (quadro cruza pacotes)."""

    _HDR = {0xFC: 16, 0xFE: 16, 0xFD: 8, 0xFA: 8, 0xF9: 8}
    # so os valores vistos em camera real; outro codec e descartado
    _AUDIO_CODECS = {0x0E: G711A}
    _AUDIO_RATES = {0x02: 8000}
    MAX_BUFFER = MAX_FRAME + 64

    def __init__(self, audio=False):
        self._buf = bytearray()
        self._audio = audio
        self.codec = None
        self.fps = 25
        self.unsupported_codec = False

    def feed(self, data):
        """Quadros completos, na ordem do fluxo: VideoFrame e, com audio=True,
        tambem AudioFrame. Info e codec de audio desconhecido sao descartados."""
        self._buf += data
        out = []
        while True:
            frame = self._next()
            if frame is None:
                break
            if frame is not False:
                out.append(frame)
        if len(self._buf) > self.MAX_BUFFER:
            del self._buf[:-3]
        return out

    def _next(self):
        buf = self._buf
        start = 0
        while True:
            i = buf.find(b"\x00\x00\x01", start)
            if i == -1:
                del buf[:-3]  # guarda um possivel start code cortado
                return None
            if i + 3 >= len(buf):
                del buf[:i]
                return None
            if buf[i + 3] in self._HDR:
                break
            start = i + 1
        del buf[:i]
        kind = buf[3]
        hlen = self._HDR[kind]
        if len(buf) < hlen:
            return None
        if kind in (0xFC, 0xFE):
            length = struct.unpack_from("<I", buf, 12)[0]
        elif kind == 0xFD:
            length = struct.unpack_from("<I", buf, 4)[0]
        else:
            length = struct.unpack_from("<H", buf, 6)[0]
        if length > MAX_FRAME:
            del buf[:1]  # cabecalho falso: ressincroniza
            return False
        if len(buf) < hlen + length:
            return None
        head = bytes(buf[:hlen])
        payload = bytes(buf[hlen:hlen + length])
        del buf[:hlen + length]
        if kind == 0xFC:
            codec = _CODECS.get(head[4] & 0x0F)
            if codec is None:
                self.unsupported_codec = True
                return False
            self.codec = codec
            self.fps = (head[5] & 0x1F) or 25
            key = True
        elif kind == 0xFD:
            if self.codec is None:
                return False  # P antes do primeiro I: sem referencia
            key = False
        elif kind == 0xFA and self._audio:
            codec = self._AUDIO_CODECS.get(head[4])
            if codec is None or not payload:
                return False
            return AudioFrame(codec, payload, self._AUDIO_RATES.get(head[5], DEFAULT_AUDIO_RATE))
        else:
            return False
        nals = split_annexb(payload)
        if not nals:
            return False
        return VideoFrame(self.codec, nals, key, self.fps)


# ------------------------------------------------------------ reproducao


class Playback:
    """Reproduz (PLAY) ou baixa (DOWNLOAD) uma gravacao. start()/stop()."""

    def __init__(self, session, record, mode=PLAY, on_codec=None, on_access_unit=None,
                 on_state=None, on_progress=None, save_dir=None):
        if mode not in (PLAY, DOWNLOAD):
            raise ValueError("modo inválido")
        if not isinstance(record, Record) or not _valid_token(record.token):
            raise ValueError("gravação invalida")
        if save_dir is not None and not os.path.isdir(save_dir):
            raise ValueError("pasta de destino inexistente")
        self.session = session
        self.record = record
        self.mode = mode
        self.on_codec = on_codec or (lambda codec: None)
        self.on_access_unit = on_access_unit or (lambda nals, pts_us: None)
        self.on_state = on_state or (lambda kind, msg: None)
        self.on_progress = on_progress or (lambda done, total: None)
        self.save_dir = save_dir
        self.codec = None
        self.saved_path = None
        self._stop = threading.Event()
        self._sock = None
        self._thread = None
        self._file = None
        self._part = None
        self._final = None

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run, name=f"dvrip-play-{self.session.name}", daemon=True
        )
        self._thread.start()

    def stop(self):
        """Pede a parada sem bloquear; join() espera. Arquivo parcial e apagado."""
        self._stop.set()
        sock = self._sock
        if sock is not None:
            close_socket(sock)

    def join(self, timeout=None):
        if self._thread is not None:
            self._thread.join(timeout)

    @property
    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def is_keyframe(self, nals):
        if self.codec == "h264":
            return H264Depacketizer.is_keyframe(nals)
        return HevcDepacketizer.is_keyframe(nals)

    # ------------------------------------------------------------ interno

    def _emit(self, kind, msg=None):
        if not self._stop.is_set():
            self.on_state(kind, msg or "")

    def _op_body(self, action):
        rec = self.record
        return {
            "Name": "OPPlayBack",
            "OPPlayBack": {
                "Action": action,
                "StartTime": rec.begin.strftime(TIME_FMT),
                "EndTime": rec.end.strftime(TIME_FMT),
                "Parameter": {
                    "PlayMode": "ByName",
                    "FileName": rec.token,
                    "StreamType": 0,
                    "Value": 0,
                    "TransMode": "TCP",
                    "Channel": rec.channel,
                },
            },
        }

    def _run(self):
        started = False
        complete = False
        try:
            self._emit(CONNECTING, "Abrindo gravação")
            self._open()
            started = True
            complete = self._stream()
        except DvripError as e:
            self._emit(e.kind, str(e))
        except OSError as e:
            self._emit(OFFLINE, net_reason(e))
        finally:
            sock, self._sock = self._sock, None
            if sock is not None:
                close_socket(sock)
            if started:
                self._send_stop()
            saved = self._finish_file(complete and not self._stop.is_set())
        if complete and not self._stop.is_set():
            if saved:
                self._emit(PLAYBACK_DONE, "Gravação concluida")
            else:
                self._emit(FATAL, "Falha ao salvar a gravação")

    def _open(self):
        sess = self.session
        sock = sess.open_data_socket()
        self._sock = sock
        if self._stop.is_set():
            raise DvripError(OFFLINE, "Cancelado")
        sock.settimeout(REPLY_TIMEOUT)
        body = self._op_body("Claim")
        body["SessionID"] = "0x%08X" % sess.session_id
        refused = DvripError(FATAL, "A câmera não aceitou a reproducao remota")
        try:
            sock.sendall(pack_packet(sess.session_id, 0, MSG_PLAY_CLAIM, body))
            for _ in range(4):
                pkt = read_packet(sock, MAX_JSON)
                if pkt.msgid in (MSG_PLAY_CLAIM, MSG_PLAY_CLAIM + 1):
                    break
            else:
                raise refused
        except OSError:
            if self._stop.is_set():
                raise
            raise refused from None
        sock.settimeout(DATA_IDLE_TIMEOUT)
        ret = reply_ret(decode_json(pkt.data))
        if ret not in RET_OK:
            raise _play_error(ret)
        action = "Start" if self.mode == PLAY else "DownloadStart"
        ret = reply_ret(sess.request(MSG_PLAY, self._op_body(action)))
        if ret not in RET_OK:
            raise _play_error(ret)

    def _send_stop(self):
        action = "Stop" if self.mode == PLAY else "DownloadStop"
        try:
            self.session.request(MSG_PLAY, self._op_body(action))
        except DvripError:
            pass

    def _stream(self):
        """True se o fluxo terminou pela camera (fim do arquivo)."""
        parser = FrameParser()
        expected = self.record.size_kb * 1024 if self.record.size_kb else None
        received = 0
        pts = 0.0
        t0 = None
        while not self._stop.is_set():
            pkt = read_packet(self._sock, MAX_MEDIA_PACKET)
            if pkt.msgid == MSG_PLAY_EOF:
                return True
            if pkt.msgid not in (MSG_PLAY_DATA, MSG_DOWNLOAD_DATA):
                continue
            if not pkt.data:
                return True
            received += len(pkt.data)
            if received > MAX_DOWNLOAD:
                raise DvripError(FATAL, "Gravação maior que o limite")
            for frame in parser.feed(pkt.data):
                if self._stop.is_set():
                    return False
                if self.codec is None:
                    self.codec = frame.codec
                    self.on_codec(frame.codec)
                    self._open_file()
                    self._emit(LIVE, f"Gravação — vídeo {frame.codec.upper()}")
                elif frame.codec != self.codec:
                    raise DvripError(FATAL, "Codec mudou no meio da gravação")
                pts_us = int(pts)
                pts += 1_000_000 / frame.fps
                if self.mode == PLAY:
                    t0 = self._pace(t0, pts_us)
                self._write(frame.nals)
                self.on_access_unit(frame.nals, pts_us)
            if parser.unsupported_codec and self.codec is None:
                raise DvripError(UNSUPPORTED, "Codec da gravação não suportado")
            self.on_progress(received, expected)
            if pkt.end_flag == 1:
                return True
        return False

    def _pace(self, t0, pts_us):
        now = time.monotonic()
        if t0 is None or now - (t0 + pts_us / 1e6) > 2.0:
            return now - pts_us / 1e6  # atrasou demais: realinha
        delay = t0 + pts_us / 1e6 - now
        if delay > 0:
            self._stop.wait(min(delay, 1.0))
        return t0

    def _open_file(self):
        if self.save_dir is None:
            return
        ext = ".h265" if self.codec == "hevc" else ".h264"
        base = os.path.join(self.save_dir, self.record.local_basename())
        for n in range(100):
            final = base + (f"-{n}" if n else "") + ext
            if not os.path.exists(final) and not os.path.exists(final + ".part"):
                break
        else:
            raise DvripError(FATAL, "Não ha nome livre para salvar a gravação")
        self._final, self._part = final, final + ".part"
        self._file = open(self._part, "xb")

    def _write(self, nals):
        if self._file is None:
            return
        for nal in nals:
            self._file.write(b"\x00\x00\x00\x01")
            self._file.write(nal)

    def _finish_file(self, ok):
        """True se nao havia arquivo ou se ele foi salvo inteiro."""
        f, self._file = self._file, None
        if f is None:
            return True
        try:
            f.flush()
            os.fsync(f.fileno())
        except OSError:
            ok = False
        finally:
            f.close()
        if ok:
            try:
                os.replace(self._part, self._final)
                self.saved_path = self._final
                return True
            except OSError:
                pass
        try:
            os.unlink(self._part)
        except OSError:
            pass
        return False


def _play_error(ret):
    if ret in (109, 119, 210, 211):
        return DvripError(FATAL, "Gravação não encontrada na câmera", ret=ret)
    if ret == 107:
        return DvripError(PERMISSION_DENIED, ret=ret)
    if ret in (502, 605):
        return DvripError(UNSUPPORTED, "A câmera não suporta reproducao remota", ret=ret)
    return DvripError(FATAL, f"Reproducao recusada ({ret_text(ret)})", ret=ret)
