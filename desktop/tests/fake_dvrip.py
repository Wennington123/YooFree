"""Servidor DVRIP falso (127.0.0.1, porta efemera) para testar o cliente."""

import hashlib
import json
import socket
import struct
import threading

HDR = struct.Struct("<BBBBIIBBHI")


def sofia(pw):
    md5 = hashlib.md5(pw.encode()).digest()
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    return "".join(chars[(a + b) % 62] for a, b in zip(md5[::2], md5[1::2]))


def pkt(msgid, body=None, raw=None, sid=0x2A, end=0):
    data = raw if raw is not None else json.dumps(body).encode() + b"\n\x00"
    return HDR.pack(0xFF, 0, 0, 0, sid, 0, 0, end, msgid, len(data)) + data


def recv_exact(s, n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise ConnectionError
        b += c
    return b


import os


class Locked:
    """Socket com sendall serializado (keepalive e midia no mesmo socket)."""

    def __init__(self, sock):
        self._s = sock
        self._lock = threading.Lock()

    def sendall(self, data):
        with self._lock:
            self._s.sendall(data)

    def __getattr__(self, name):
        return getattr(self._s, name)


class Fake:
    def __init__(self, password="certa", login_mode="ok", ptz_ret=100, storage=None,
                 files=None, stream=b"", chunk=7, alive=20, page_size=64, repeat_page=False, stall=False,
                 live_frames=None, live_refuse=(), live_drop_after=None, live_stall_after=None,
                 live_fps=50, login_script=None, claim_silent=False, live_mute=(),
                 main_claim=None, main_start_reply=True, channels=1, max_sessions=None):
        # claim no socket autenticado (modo python-dvr): "ok", "refuse", "silent"
        # ou "mute" (aceita e nao manda midia). Padrao pela env FAKE_MAIN_CLAIM.
        self.main_claim = main_claim or os.environ.get("FAKE_MAIN_CLAIM", "ok")
        self.main_start_reply = main_start_reply
        # camera multi-lente: ChannelNum no login; claim/start levam o canal
        self.channels = channels
        # limite de sessoes logadas ao mesmo tempo (alem dele: Ret 207)
        self.max_sessions = max_sessions
        self._logged = set()
        self.busy_refusals = 0
        self.monitor_channels = []
        self.query_channels = []
        self.main_mode_starts = 0
        self._main_conns = set()
        self.live_mute = set(live_mute)
        self.stall = stall
        # monitor (ao vivo): lista de quadros Sofia ja enquadrados, repetida em laco
        self.live_frames = live_frames or []
        self.live_refuse = set(live_refuse)
        self.live_drop_after = live_drop_after      # fecha o socket de dados apos N quadros
        self.live_stall_after = live_stall_after    # para de mandar apos N quadros
        self.live_fps = live_fps
        self.login_script = list(login_script or [])
        self.claim_silent = claim_silent
        self.claims = []
        self.monitor = []
        self.live_sent = 0
        self._claimed = {}
        self.hash = sofia(password)
        self.login_mode = login_mode
        self.ptz_ret = ptz_ret
        self.storage = storage if storage is not None else [
            {"Partition": [{"TotalSpace": "0x00007000", "RemainSpace": "0x00001000"}]}]
        self.files = files or []
        self.stream = stream
        self.chunk = chunk
        self.alive = alive
        self.page_size = page_size
        self.repeat_page = repeat_page
        self.connections = 0
        self.logins = 0
        self.keepalives = 0
        self.logouts = 0
        self.ptz = []
        self.plays = []
        self.queries = 0
        self.raw_seen = []
        self.data_conn = None
        self.lock = threading.Lock()
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self):
        self.srv.close()

    def _accept(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            with self.lock:
                self.connections += 1
            threading.Thread(target=self._conn, args=(Locked(c),), daemon=True).start()

    def _conn(self, c):
        try:
            while True:
                h = HDR.unpack(recv_exact(c, 20))
                msgid, ln = h[8], h[9]
                data = recv_exact(c, ln)
                self.raw_seen.append(data)
                body = json.loads(data.rstrip(b"\x00\n"))
                if not self._handle(c, msgid, body):
                    return
        except (OSError, ValueError, ConnectionError):
            pass
        finally:
            with self.lock:
                self._logged.discard(id(c))
            c.close()

    def _handle(self, c, msgid, body):
        if msgid == 1000:
            self._main_conns.add(id(c))
            self.logins += 1
            m = self.login_mode
            if self.login_script:
                m = self.login_script.pop(0)
            if m == "drop":
                return False
            if m == "garbage":
                c.sendall(pkt(1000, raw=b"{not json"))
                return True
            if m == "huge":
                c.sendall(HDR.pack(0xFF, 0, 0, 0, 0, 0, 0, 0, 1000, 50 * 1024 * 1024))
                return True
            if m == "slow":
                import time; time.sleep(1.0)
                c.sendall(pkt(1000, {"Ret": 100, "SessionID": "0x0000002A", "AliveInterval": 20}))
                return True
            if m == "slowdrop":
                import time; time.sleep(1.0)
                return False
            if m == "nosid":
                c.sendall(pkt(1000, {"Ret": 100}))
                return True
            if isinstance(m, int):
                c.sendall(pkt(1000, {"Ret": m}))
                return True
            ok = body.get("PassWord") == self.hash
            if ok and self.max_sessions is not None:
                with self.lock:
                    full = len(self._logged) >= self.max_sessions
                    if full:
                        self.busy_refusals += 1
                    else:
                        self._logged.add(id(c))
                if full:
                    c.sendall(pkt(1000, {"Ret": 207}))
                    return True
            c.sendall(pkt(1000, {"Ret": 100, "SessionID": "0x0000002A", "AliveInterval": self.alive,
                                 "DeviceType ": "IPC", "ChannelNum": self.channels}
                          if ok else {"Ret": 203}))
            return True
        if msgid == 1006:
            self.keepalives += 1
            c.sendall(pkt(1007, {"Ret": 100, "Name": "KeepAlive"}))
        elif msgid == 1001:
            self.logouts += 1
            c.sendall(pkt(1002, {"Ret": 100}))
        elif msgid == 1400:
            self.ptz.append(body["OPPTZControl"])
            c.sendall(pkt(1401, {"Ret": self.ptz_ret}))
        elif msgid == 1020:
            c.sendall(pkt(1021, {"Ret": 100, "StorageInfo": self.storage}))
        elif msgid == 1440:
            self.queries += 1
            q = body["OPFileQuery"]
            self.query_channels.append(q.get("Channel"))
            if self.repeat_page:
                items = self.files[: self.page_size]
            else:
                items = [f for f in self.files if not isinstance(f, dict) or str(f.get("BeginTime")) >= q["BeginTime"]][: self.page_size]
            if not items:
                c.sendall(pkt(1441, {"Ret": 119}))
            else:
                c.sendall(pkt(1441, {"Ret": 100, "OPFileQuery": items}))
        elif msgid == 1413 and id(c) in self._main_conns:
            st = body["OPMonitor"]["Parameter"]["StreamType"]
            ch = body["OPMonitor"]["Parameter"].get("Channel", 0)
            self.claims.append((body["OPMonitor"]["Action"], st, body.get("SessionID"), "main", ch))
            mc = self.main_claim
            if mc == "silent" or self.claim_silent:
                return True
            if mc == "refuse" or st in self.live_refuse:
                c.sendall(pkt(1414, {"Ret": 605}))
                return True
            c.sendall(pkt(1414, {"Ret": 100}))
            self._claimed[(st, ch, id(c))] = c if mc == "ok" else None
        elif msgid == 1413:
            st = body["OPMonitor"]["Parameter"]["StreamType"]
            ch = body["OPMonitor"]["Parameter"].get("Channel", 0)
            self.claims.append((body["OPMonitor"]["Action"], st, body.get("SessionID"), "data", ch))
            if self.claim_silent:
                return True
            if st in self.live_refuse:
                c.sendall(pkt(1414, {"Ret": 605}))
                return True
            self._claimed[(st, ch)] = c
            c.sendall(pkt(1414, {"Ret": 100}))
        elif msgid == 1410:
            op = body["OPMonitor"]
            st = op["Parameter"]["StreamType"]
            ch = op["Parameter"].get("Channel", 0)
            self.monitor.append((op["Action"], st))
            self.monitor_channels.append((op["Action"], ch))
            # claim no proprio socket (modo main) ou no de dados (st, canal)
            key = (st, ch, id(c)) if (st, ch, id(c)) in self._claimed else (st, ch)
            main = self._claimed.get(key) is c
            if main and op["Action"] == "Start":
                self.main_mode_starts += 1
            if op["Action"] == "Start" and st in self.live_refuse:
                c.sendall(pkt(1411, {"Ret": 605}))
                return True
            if self.main_start_reply == "refuse" and main and op["Action"] == "Start":
                c.sendall(pkt(1411, {"Ret": 605}))
                self._claimed.pop(key, None)
                return True
            if not (main and self.main_start_reply is False):
                c.sendall(pkt(1411, {"Ret": 100}))
            dc = self._claimed.pop(key, None) if op["Action"] == "Start" else None
            if dc is not None and st not in self.live_mute:
                threading.Thread(target=self._send_live, args=(dc,), daemon=True).start()
        elif msgid == 1424:
            self.data_conn = c
            c.sendall(pkt(1425, {"Ret": 100}))
        elif msgid == 1420:
            action = body["OPPlayBack"]["Action"]
            self.plays.append(action)
            c.sendall(pkt(1421, {"Ret": 100}))
            if action in ("Start", "DownloadStart"):
                threading.Thread(target=self._send_stream, args=(action,), daemon=True).start()
        return True

    def _send_stream(self, action):
        msg = 1422 if action == "Start" else 1426
        s = self.stream
        parts = [s[i:i + self.chunk] for i in range(0, len(s), self.chunk)]
        if self.stall:
            parts = parts[: len(parts) // 2]
        try:
            for i, p in enumerate(parts):
                last = i == len(parts) - 1 and not self.stall
                self.data_conn.sendall(pkt(msg, raw=p, end=1 if last else 0))
        except OSError:
            pass


    def _send_live(self, dc):
        import time
        n = 0
        try:
            while self.live_frames:
                for fr in self.live_frames:
                    if self.live_drop_after is not None and n >= self.live_drop_after:
                        dc.shutdown(socket.SHUT_RDWR)
                        dc.close()
                        return
                    if self.live_stall_after is not None and n >= self.live_stall_after:
                        time.sleep(0.2)
                        continue
                    for i in range(0, len(fr), 32000):
                        dc.sendall(pkt(1412, raw=fr[i:i + 32000]))
                    n += 1
                    with self.lock:
                        self.live_sent += 1
                    time.sleep(1 / self.live_fps)
        except OSError:
            pass


def sofia_frames(path, codec, limit=120):
    """Quadros Sofia (FC=I, FD=P) a partir de um Annex-B real (via PyAV)."""
    import av
    out = []
    code = 2 if codec == "h264" else 3
    with av.open(path, format=codec) as c:
        for i, pk in enumerate(p for p in c.demux(video=0) if p.size):
            if i == limit:
                break
            d = bytes(pk)
            if pk.is_keyframe:
                head = b"\x00\x00\x01\xfc" + bytes([code, 25, 80, 45]) + struct.pack("<II", 0, len(d))
            else:
                head = b"\x00\x00\x01\xfd" + struct.pack("<I", len(d))
            out.append(head + d)
    return out


def h264_stream(n_frames=10, codec=2, fps=25):
    """I + P... com um quadro de audio no meio; devolve (bytes, lista de AUs)."""
    out = bytearray()
    aus = []
    if codec == 2:
        idr = [b"\x67\x42\x00\x1f\xaa", b"\x68\xce\x3c\x80", b"\x65\x88\x84" + bytes(range(1, 200))]
        pnal = lambda i: [b"\x41\x9a" + bytes([i % 250 + 1]) * 50]  # noqa: E731
    else:
        idr = [b"\x40\x01\x0c", b"\x42\x01\x01", b"\x44\x01\xc1", b"\x26\x01\xaf" + bytes(range(1, 150))]
        pnal = lambda i: [b"\x02\x01\xd0" + bytes([i % 250 + 1]) * 40]  # noqa: E731
    for i in range(n_frames):
        nals = idr if i == 0 else pnal(i)
        payload = b"".join(b"\x00\x00\x00\x01" + n for n in nals)
        if i == 0:
            out += b"\x00\x00\x01\xfc" + bytes([codec, fps, 80, 45]) + struct.pack("<II", 0, len(payload))
        else:
            out += b"\x00\x00\x01\xfd" + struct.pack("<I", len(payload))
        out += payload
        aus.append(nals)
        if i == 3:
            out += b"\x00\x00\x01\xfa" + bytes([0x0E, 2]) + struct.pack("<H", 6) + b"\xd5" * 6
    return bytes(out), aus
