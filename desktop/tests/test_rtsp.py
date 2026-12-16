"""RTSP/SDP/codec (paridade com o Android 1.1.0), muxer H.264/HEVC e ONVIF PTZ."""
import base64
import http.server
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from yoofree import rtsp  # noqa: E402
from yoofree.muxer import Mp4Muxer  # noqa: E402
from yoofree.onvif_ptz import OnvifPtz  # noqa: E402
from yoofree.rtsp import (  # noqa: E402
    AUTH_FAILED,
    CodecProbe,
    LIVE,
    PROFILE_RTSP,
    PROFILE_YOOSEE,
    RtspClient,
    _aggregate_url,
    parse_sdp,
)


def wait_until(cond, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


H264_NALS = [
    b"\x67\x42\x00\x1f\xaa",              # SPS
    b"\x68\xce\x3c\x80",                  # PPS
    b"\x65\x88\x84" + bytes(range(1, 40)),  # IDR
    b"\x41\x9a\x11\x22\x33",              # P
]
HEVC_NALS = [
    b"\x40\x01\x0c",                      # VPS
    b"\x42\x01\x01",                      # SPS
    b"\x44\x01\xc1",                      # PPS
    b"\x26\x01\xaf" + bytes(range(1, 40)),  # IDR
    b"\x02\x01\xd0\x11\x22\x33",          # TRAIL
]


class FakeRtsp:
    """Servidor RTSP minimo em 127.0.0.1 para exercitar o cliente."""

    def __init__(self, mode="yoosee", codec="h264", password="", auth="basic",
                 channel=0, sdp_codec=True):
        self.mode = mode
        self.codec = codec
        self.password = password
        self.auth = auth
        self.channel = channel
        self.sdp_codec = sdp_codec
        self.requests = []
        self.auth_ok = 0
        self.auth_bad = 0
        self.conns = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._srv = socket.socket()
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self.port = self._srv.getsockname()[1]
        self._srv.listen(8)
        self._srv.settimeout(0.2)
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        try:
            self._srv.close()
        except OSError:
            pass
        self._thread.join(3)

    def _accept(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.conns += 1
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        conn.settimeout(0.3)
        buf = b""
        send_lock = threading.Lock()
        sender = None
        try:
            while not self._stop.is_set():
                try:
                    data = conn.recv(4096)
                except socket.timeout:
                    continue
                if not data:
                    break
                buf += data
                while b"\r\n\r\n" in buf:
                    head, buf = buf.split(b"\r\n\r\n", 1)
                    text = head.decode("ascii", "replace")
                    lines = text.split("\r\n")
                    try:
                        method, url = lines[0].split(" ")[:2]
                    except ValueError:
                        continue
                    headers = {}
                    for line in lines[1:]:
                        k, _, v = line.partition(":")
                        headers[k.strip().lower()] = v.strip()
                    with self._lock:
                        self.requests.append((method, url, headers))
                    if method == "OPTIONS":
                        self._reply(conn, send_lock, 200,
                                    "Public: OPTIONS, DESCRIBE, SETUP, PLAY, GET_PARAMETER")
                    elif method == "DESCRIBE":
                        if self.mode == "yoosee":
                            self._reply(conn, send_lock, 400)
                        else:
                            sdp = self._sdp()
                            self._reply(conn, send_lock, 200,
                                        "Content-Type: application/sdp", sdp)
                    elif method == "SETUP":
                        if not self._check_auth(conn, send_lock, headers):
                            continue
                        self._reply(
                            conn, send_lock, 200,
                            "Session: 987654;timeout=60\r\n"
                            f"Transport: RTP/AVP/TCP;unicast;interleaved={self.channel}-{self.channel + 1}",
                        )
                    elif method == "PLAY":
                        if not self._check_auth(conn, send_lock, headers):
                            continue
                        self._reply(conn, send_lock, 200, "Session: 987654")
                        if sender is None:
                            sender = threading.Thread(
                                target=self._stream, args=(conn, send_lock), daemon=True
                            )
                            sender.start()
                    elif method in ("GET_PARAMETER", "SET_PARAMETER"):
                        if method == "GET_PARAMETER":
                            self._reply(conn, send_lock, 200, "Session: 987654")
                    else:
                        self._reply(conn, send_lock, 200)
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _check_auth(self, conn, send_lock, headers):
        if not self.password:
            return True
        auth = headers.get("authorization", "")
        if self.auth == "basic":
            expected = "Basic " + base64.b64encode(
                f"admin:{self.password}".encode()).decode()
            ok = auth == expected
        else:
            ok = auth.lower().startswith("digest ")
        if ok:
            self.auth_ok += 1
            return True
        self.auth_bad += 1
        if self.auth == "basic":
            challenge = 'Basic realm="cam"'
        else:
            challenge = 'Digest realm="cam", nonce="abc123", qop="auth"'
        self._reply(conn, send_lock, 401, f"WWW-Authenticate: {challenge}")
        return False

    def _sdp(self):
        if self.codec == "h264":
            sprop = base64.b64encode(H264_NALS[0]).decode() + "," + base64.b64encode(H264_NALS[1]).decode()
            lines = [
                "v=0",
                "m=video 0 RTP/AVP 96 97",
                "a=rtpmap:96 H264/90000",
                f"a=fmtp:96 packetization-mode=1; sprop-parameter-sets={sprop}",
                "a=control:trackID=0",
                "m=audio 0 RTP/AVP 0 8",
                "a=rtpmap:0 PCMU/8000",
                "a=control:trackID=1",
            ]
        else:
            vps = base64.b64encode(HEVC_NALS[0]).decode()
            sps = base64.b64encode(HEVC_NALS[1]).decode()
            pps = base64.b64encode(HEVC_NALS[2]).decode()
            lines = [
                "v=0",
                "m=video 0 RTP/AVP 96",
                "a=rtpmap:96 H265/90000",
                f"a=fmtp:96 sprop-vps={vps}; sprop-sps={sps}; sprop-pps={pps}",
                "a=control:trackID=0",
            ]
        return "\r\n".join(lines) + "\r\n"

    def _reply(self, conn, lock, code, extra="", body=""):
        reasons = {200: "OK", 400: "Bad Request", 401: "Unauthorized"}
        payload = body.encode() if isinstance(body, str) else body
        head = f"RTSP/1.0 {code} {reasons.get(code, 'Err')}\r\nCSeq: 1\r\n"
        if extra:
            head += extra + "\r\n"
        if payload:
            head += f"Content-Length: {len(payload)}\r\n"
        data = (head + "\r\n").encode() + payload
        with lock:
            conn.sendall(data)

    def _stream(self, conn, lock):
        nals = H264_NALS if self.codec == "h264" else HEVC_NALS
        seq = 0
        ts = 90000
        pt = 96
        try:
            while not self._stop.is_set():
                # audio G.711 multiplexado no canal de video: deve ser ignorado
                if self.mode != "yoosee":
                    audio = struct.pack(">BBHII", 0x80, pt + 8, seq, ts // 2, 7) + b"\x55" * 10
                    self._send_interleaved(conn, lock, audio)
                    seq = (seq + 1) & 0xFFFF
                for i, nal in enumerate(nals):
                    marker = 0x80 if i == len(nals) - 1 else 0
                    pkt = struct.pack(">BBHII", 0x80, marker | pt, seq, ts, 1) + nal
                    self._send_interleaved(conn, lock, pkt)
                    seq = (seq + 1) & 0xFFFF
                ts += 3000
                time.sleep(0.02)
        except OSError:
            pass

    def _send_interleaved(self, conn, lock, pkt):
        frame = struct.pack(">BBH", 0x24, self.channel, len(pkt)) + pkt
        with lock:
            conn.sendall(frame)


class SdpTests(unittest.TestCase):
    def test_multiplos_pts_e_sprop(self):
        sdp = (
            "v=0\r\nm=video 0 RTP/AVP 96 97\r\n"
            "a=rtpmap:96 H264/90000\r\n"
            "a=fmtp:96 packetization-mode=1; sprop-parameter-sets=Z0IAH5WoFAFuQA==,aM48gA==\r\n"
            "a=control:trackID=0\r\n"
            "m=audio 0 RTP/AVP 99\r\n"
            "a=rtpmap:99 PCMA/8000\r\n"
            "a=control:trackID=1\r\n"
        )
        info = parse_sdp(sdp, "rtsp://192.168.1.2/cam", "192.168.1.2", 554)
        self.assertEqual(info["video_codec"], "h264")
        self.assertEqual(info["video_pts"], {96, 97})
        self.assertEqual(info["audio_pts"], {99})
        self.assertEqual(info["video_url"], "rtsp://192.168.1.2/cam/trackID=0")
        self.assertEqual(info["audio_url"], "rtsp://192.168.1.2/cam/trackID=1")
        self.assertEqual(info["sps"][0], 0x67)
        self.assertEqual(info["pps"][0], 0x68)

    def test_codec_pelo_sprop_hevc_e_control_absoluto(self):
        sdp = (
            "v=0\r\nm=video 0 RTP/AVP 98\r\n"
            "a=rtpmap:98 H265/90000\r\n"
            "a=fmtp:98 sprop-vps=QAEMAf//AWAAAAMAgAAAAwAAAwB4gQ==; "
            "sprop-sps=QgEBAWAAAAMAgAAAAwAAAwB4oAMAgA==; "
            "sprop-pps=RAHBcrRiQA==\r\n"
            "a=control:rtsp://10.0.0.5:10554/tcp/av0_0\r\n"
        )
        info = parse_sdp(sdp, "rtsp://10.0.0.5:10554/tcp/av0_0", "10.0.0.5", 10554)
        self.assertEqual(info["video_codec"], "hevc")
        self.assertEqual(info["video_url"], "rtsp://10.0.0.5:10554/tcp/av0_0")
        self.assertIsNotNone(info["vps"])
        self.assertIsNotNone(info["sps"])
        self.assertIsNotNone(info["pps"])

    def test_control_estrela_e_agregacao(self):
        sdp = "v=0\r\nm=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\na=control:*\r\n"
        info = parse_sdp(sdp, "rtsp://h/onvif1", "h", 554)
        self.assertIsNone(info["video_url"])
        self.assertEqual(_aggregate_url("rtsp://h/onvif1/track1"), "rtsp://h/onvif1")
        self.assertEqual(_aggregate_url("rtsp://h/cam/trackID=0"), "rtsp://h/cam")

    def test_probe_vota_hevc_e_h264(self):
        p = CodecProbe()
        self.assertIsNone(p.observe(0x40, 10))
        self.assertIsNone(p.observe(0x42, 10))
        self.assertEqual(p.observe(0x44, 10), "hevc")
        p = CodecProbe()
        self.assertIsNone(p.observe(0x67, 10))
        self.assertIsNone(p.observe(0x68, 10))
        self.assertEqual(p.observe(0x65, 10), "h264")


class RtspClientTests(unittest.TestCase):
    def run_client(self, server, **kw):
        states, aus, codecs = [], [], []
        lock = threading.Lock()

        def on_au(nals, pts):
            with lock:
                aus.append((nals, pts))

        client = RtspClient(
            "127.0.0.1", port=server.port, password=kw.pop("password", ""),
            profile=kw.pop("profile", PROFILE_YOOSEE),
            on_state=lambda k, m: states.append(k),
            on_access_unit=on_au, on_codec=codecs.append,
            name="test", **kw,
        )
        client.start()
        self.addCleanup(client.stop)
        return client, states, aus, codecs

    def test_yoosee_direto_h264_sem_tela_preta(self):
        """Yoosee que manda H.264 em /onvif1/track1 (antes ficava preto)."""
        srv = FakeRtsp(mode="yoosee", codec="h264")
        self.addCleanup(srv.close)
        client, states, aus, codecs = self.run_client(srv)
        self.assertTrue(wait_until(lambda: len(aus) >= 3), states)
        self.assertEqual(client.codec, "h264")
        self.assertIn("h264", codecs)
        self.assertEqual(states[-1], LIVE)
        self.assertTrue(any(m == "SETUP" and url.endswith("/onvif1/track1")
                            for m, url, _ in srv.requests))
        self.assertNotIn("DESCRIBE", [m for m, _, _ in srv.requests])
        # primeiro AU tem SPS+PPS+IDR
        self.assertTrue(client.is_keyframe(aus[0][0]))

    def test_rtsp_sdp_multipts_canal_negociado_e_audio_ignorado(self):
        srv = FakeRtsp(mode="rtsp", codec="h264", channel=2)
        self.addCleanup(srv.close)
        client, states, aus, codecs = self.run_client(srv, profile=PROFILE_RTSP)
        self.assertTrue(wait_until(lambda: len(aus) >= 3), states)
        self.assertEqual(client.codec, "h264")
        self.assertEqual(codecs[0], "h264")
        self.assertIn("DESCRIBE", [m for m, _, _ in srv.requests])
        # canal 2 negociado no Transport; se o cliente ignorasse, nao viria AU
        self.assertTrue(all(n for nals, _ in aus for n in nals))
        # nenhum NAL de audio (0x55) entrou no video
        self.assertFalse(any(b"\x55" * 8 in n for nals, _ in aus for n in nals))

    def test_rtsp_hevc_pelo_sdp(self):
        srv = FakeRtsp(mode="rtsp", codec="hevc")
        self.addCleanup(srv.close)
        client, states, aus, codecs = self.run_client(srv, profile=PROFILE_RTSP)
        self.assertTrue(wait_until(lambda: len(aus) >= 2), states)
        self.assertEqual(client.codec, "hevc")
        self.assertEqual(codecs[0], "hevc")
        self.assertTrue(client.is_keyframe(aus[0][0]))

    def test_basic_auth(self):
        srv = FakeRtsp(mode="yoosee", codec="h264", password="segredo", auth="basic")
        self.addCleanup(srv.close)
        client, states, aus, codecs = self.run_client(srv, password="segredo")
        self.assertTrue(wait_until(lambda: len(aus) >= 2), states)
        self.assertEqual(client.codec, "h264")
        self.assertGreaterEqual(srv.auth_ok, 1)

    def test_basic_senha_errada_para_na_primeira(self):
        srv = FakeRtsp(mode="yoosee", codec="h264", password="segredo", auth="basic")
        self.addCleanup(srv.close)
        client, states, aus, codecs = self.run_client(srv, password="errada")
        self.assertTrue(wait_until(lambda: not client.alive, timeout=6), states)
        self.assertEqual(states[-1], AUTH_FAILED)
        self.assertEqual(srv.auth_ok, 0)
        # 1 tentativa: o primeiro SETUP ja devolve 401 e nao tenta de novo
        self.assertLessEqual(srv.auth_bad, 2)

    def test_digest_auth(self):
        srv = FakeRtsp(mode="rtsp", codec="h264", password="segredo", auth="digest")
        self.addCleanup(srv.close)
        client, states, aus, codecs = self.run_client(
            srv, password="segredo", profile=PROFILE_RTSP)
        self.assertTrue(wait_until(lambda: len(aus) >= 2), states)
        self.assertEqual(client.codec, "h264")
        self.assertGreaterEqual(srv.auth_ok, 1)


class MuxerTests(unittest.TestCase):
    def test_h264_gravacao_comeca_no_keyframe_e_espera_reconexao(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "h264.mp4")
            sps, pps = H264_NALS[0], H264_NALS[1]
            idr, p = H264_NALS[2], H264_NALS[3]
            m = Mp4Muxer(path, None, sps, pps, avc=True)
            m.add_access_unit([p], 0)          # antes do IDR: descartado
            m.add_access_unit([sps, pps, idr], 40_000)
            m.add_access_unit([p], 80_000)
            m.wait_for_next_keyframe()         # reconectou
            m.add_access_unit([p], 120_000)    # descartado ate o IDR
            m.add_access_unit([idr], 160_000)
            m.close()
            self.assertEqual(m.sample_count, 3)
            with open(path, "rb") as fh:
                data = fh.read()
            self.assertIn(b"ftyp", data)
            self.assertIn(b"avc1", data)
            self.assertIn(b"avcC", data)
            self.assertIn(b"moov", data)
            self.assertIn(b"stss", data)

    def test_hevc_continua_funcionando(self):
        vps, sps, pps, idr = HEVC_NALS[0], HEVC_NALS[1], HEVC_NALS[2], HEVC_NALS[3]
        p = HEVC_NALS[4]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "hevc.mp4")
            m = Mp4Muxer(path, vps, sps, pps)
            m.add_access_unit([p], 0)  # descartado antes do keyframe
            m.add_access_unit([vps, sps, pps, idr], 40_000)
            m.add_access_unit([p], 80_000)
            m.close()
            self.assertEqual(m.sample_count, 2)
            with open(path, "rb") as fh:
                data = fh.read()
            self.assertIn(b"hvc1", data)
            self.assertIn(b"hvcC", data)


class FakeOnvif(http.server.BaseHTTPRequestHandler):
    hits = []
    require_auth = True

    def log_message(self, *args):
        pass

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode("utf-8", "replace")
        if self.require_auth and not (self.headers.get("Authorization") or "").startswith("Basic "):
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="cam"')
            self.end_headers()
            return
        FakeOnvif.hits.append((self.path, self.headers.get("SOAPAction"), body))
        if "GetProfiles" in body:
            resp = ("<s:Envelope><s:Body><GetProfilesResponse><Profiles>"
                    "<ProfileToken>tok-cam</ProfileToken></Profiles>"
                    "</GetProfilesResponse></s:Body></s:Envelope>")
        else:
            resp = "<s:Envelope><s:Body><Response/></s:Body></s:Envelope>"
        data = resp.encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class OnvifTests(unittest.TestCase):
    def test_probe_move_fallback_e_senha(self):
        FakeOnvif.hits = []
        FakeOnvif.require_auth = True
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeOnvif)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))

        onvif = OnvifPtz("127.0.0.1", password="segredo", port=port)
        self.addCleanup(onvif.shutdown)
        result = []
        onvif.probe(result.append)
        self.assertTrue(wait_until(lambda: result, timeout=4))
        self.assertEqual(result, [True])
        self.assertTrue(onvif.available)
        self.assertEqual(onvif.token, "tok-cam")

        failed = []
        onvif.send("LEFT", on_fail=lambda: failed.append(1))
        onvif.send("STOP", on_fail=lambda: failed.append(2))
        self.assertTrue(wait_until(lambda: len(FakeOnvif.hits) >= 3, timeout=4))
        self.assertEqual(FakeOnvif.hits[0][0], "/onvif/media_service")
        ptz_hits = [h for h in FakeOnvif.hits if h[0] == "/onvif/ptz_service"]
        self.assertEqual(len(ptz_hits), 2)
        moves = [h for h in ptz_hits if "ContinuousMove" in h[1]]
        self.assertTrue(any("tok-cam" in h[2] and "PanTilt" in h[2] for h in moves))
        self.assertTrue(any("Stop" in h[1] for h in ptz_hits))
        self.assertEqual(failed, [])

    def test_porta_fechada_cai_no_fallback(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        onvif = OnvifPtz("127.0.0.1", port=port)
        self.addCleanup(onvif.shutdown)
        res = []
        onvif.probe(res.append)
        self.assertTrue(wait_until(lambda: res, timeout=4))
        self.assertEqual(res, [False])
        failed = []
        onvif.send("RIGHT", on_fail=lambda: failed.append("rtsp"))
        self.assertTrue(wait_until(lambda: failed, timeout=4))
        self.assertEqual(failed, ["rtsp"])


if __name__ == "__main__":
    unittest.main()
