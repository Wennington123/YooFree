import io
import logging
import os
import random
import socket
import sys
import tempfile
import time
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fake_dvrip import Fake, h264_stream, sofia  # noqa: E402
from yoofree import dvrip, dvrip_ptz, dvrip_records as rec  # noqa: E402
from yoofree.dvrip import DvripError, DvripSession  # noqa: E402

PW = "S3nh@-teste-xyz"


class Leak:
    """Junta tudo o que poderia vazar: estados, excecoes, logging."""

    def __init__(self):
        self.texts = []
        self.log = io.StringIO()
        h = logging.StreamHandler(self.log)
        logging.getLogger().addHandler(h)
        logging.getLogger().setLevel(logging.DEBUG)

    def on_state(self, kind, msg):
        self.texts.append(f"{kind} {msg}")

    def exc(self, e):
        self.texts += [str(e), repr(e), repr(e.args)]

    def assert_clean(self, tc, password=PW):
        blob = "\n".join(self.texts) + self.log.getvalue()
        tc.assertNotIn(password, blob)
        tc.assertNotIn(sofia(password), blob)


def closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class SessionTests(unittest.TestCase):
    def sess(self, fake, pw=PW, leak=None, user="admin"):
        return DvripSession("127.0.0.1", pw, user=user, port=fake.port,
                            on_state=leak.on_state if leak else None)

    def test_wrong_password_sent_once_never_again(self):
        f = Fake(password="outra")
        leak = Leak()
        s = self.sess(f, leak=leak)
        with self.assertRaises(DvripError) as cm:
            s.login()
        self.assertEqual(cm.exception.kind, dvrip.AUTH_FAILED)
        self.assertIn(cm.exception.kind, dvrip.DVRIP_AUTH_KINDS)
        leak.exc(cm.exception)
        conns = f.connections
        with self.assertRaises(DvripError) as cm2:
            s.login()
        leak.exc(cm2.exception)
        s2 = self.sess(f, leak=leak)  # instancia nova, mesma senha
        with self.assertRaises(DvripError) as cm3:
            s2.login()
        self.assertEqual(cm3.exception.kind, dvrip.AUTH_FAILED)
        time.sleep(0.1)
        self.assertEqual(f.logins, 1)
        self.assertEqual(f.connections, conns)
        self.assertIsNone(s._pw_hash)
        leak.assert_clean(self)
        f.close()

    def test_drop_during_login_is_terminal(self):
        for mode in ("drop", "garbage", "huge", "nosid", 101):
            f = Fake(password=PW, login_mode=mode)
            leak = Leak()
            s = self.sess(f, leak=leak)
            with self.assertRaises(DvripError) as cm:
                s.login(timeout=2)
            self.assertEqual(cm.exception.kind, dvrip.AUTH_UNKNOWN, mode)
            leak.exc(cm.exception)
            with self.assertRaises(DvripError):
                s.login()
            time.sleep(0.05)
            self.assertEqual(f.logins, 1, mode)
            leak.assert_clean(self)
            f.close()

    def test_typed_codes(self):
        for ret, kind, terminal in ((205, dvrip.ACCOUNT_LOCKED, True), (206, dvrip.ACCOUNT_LOCKED, True),
                                    (113, dvrip.USER_NOT_FOUND, True), (204, dvrip.USER_NOT_FOUND, True),
                                    (106, dvrip.AUTH_FAILED, True), (104, dvrip.ALREADY_LOGGED_IN, False),
                                    (107, dvrip.PERMISSION_DENIED, False)):
            f = Fake(login_mode=ret)
            s = self.sess(f, pw=f"pw-{ret}")
            with self.assertRaises(DvripError) as cm:
                s.login()
            self.assertEqual((cm.exception.kind, cm.exception.ret), (kind, ret))
            self.assertEqual(kind in dvrip.DVRIP_TERMINAL_KINDS, terminal)
            f.close()

    def test_offline_and_empty_password(self):
        s = DvripSession("127.0.0.1", PW, port=closed_port())
        with self.assertRaises(DvripError) as cm:
            s.login(timeout=1)
        self.assertEqual(cm.exception.kind, dvrip.OFFLINE)
        self.assertNotIn(cm.exception.kind, dvrip.DVRIP_TERMINAL_KINDS)
        f = Fake()
        s = DvripSession("127.0.0.1", "", port=f.port)
        with self.assertRaises(DvripError) as cm:
            s.login()
        self.assertEqual(cm.exception.kind, dvrip.NEED_PASSWORD)
        time.sleep(0.05)
        self.assertEqual(f.connections, 0)
        f.close()

    def test_login_keepalive_ptz_logout(self):
        f = Fake(password=PW, alive=1)
        leak = Leak()
        s = self.sess(f, leak=leak)
        s.login()
        self.assertTrue(s.logged_in)
        self.assertEqual(s.session_id, 0x2A)
        ptz = dvrip_ptz.DvripPtz(s)
        ptz.start(dvrip_ptz.UP_LEFT, speed=99)
        ptz.start(dvrip_ptz.ZOOM_IN)  # troca: para o anterior antes
        ptz.goto_preset(3)
        with self.assertRaises(ValueError):
            ptz.set_preset(0)
        time.sleep(3.4)  # periodo minimo do keepalive = 3 s
        self.assertGreaterEqual(f.keepalives, 1)
        s.logout()  # deve parar o zoom ativo antes
        cmds = [(p["Command"], p["Parameter"]["Preset"], p["Parameter"]["Step"]) for p in f.ptz]
        self.assertEqual(cmds, [("DirectionLeftUp", 65535, 8), ("DirectionLeftUp", -1, 8),
                                ("ZoomTile", 65535, 5), ("GotoPreset", 3, 5), ("ZoomTile", -1, 5)])
        time.sleep(0.05)
        self.assertEqual(f.logouts, 1)
        self.assertEqual(s.state, dvrip.CLOSED)
        self.assertEqual(f.logins, 1)
        leak.assert_clean(self)
        f.close()

    def test_ptz_unsupported(self):
        f = Fake(password=PW, ptz_ret=118)
        s = self.sess(f)
        s.login()
        ptz = dvrip_ptz.DvripPtz(s)
        with self.assertRaises(DvripError) as cm:
            ptz.start(dvrip_ptz.LEFT)
        self.assertEqual(cm.exception.kind, dvrip.UNSUPPORTED)
        self.assertIs(ptz.supported, False)
        n = len(f.ptz)
        with self.assertRaises(DvripError):
            ptz.goto_preset(1)
        self.assertEqual(len(f.ptz), n)
        s.logout()
        f.close()

    def test_server_drop_goes_offline_without_relogin(self):
        f = Fake(password=PW)
        states = []
        s = DvripSession("127.0.0.1", PW, port=f.port, on_state=lambda k, m: states.append(k))
        s.login()
        f.close()
        f.data_conn = None
        # derruba a conexao do lado do servidor
        s._sock.shutdown(socket.SHUT_RD)
        with self.assertRaises(DvripError) as cm:
            dvrip_ptz.DvripPtz(s).start(dvrip_ptz.UP)
        self.assertEqual(cm.exception.kind, dvrip.OFFLINE)
        time.sleep(0.2)
        self.assertEqual(f.logins, 1)
        self.assertEqual(states[-1], dvrip.OFFLINE)


def files(n, bad=()):
    out = []
    for i in range(n):
        h, m = divmod(i, 60)
        out.append({"BeginTime": f"2026-12-01 {h:02d}:{m:02d}:00", "EndTime": f"2026-12-01 {h:02d}:{m:02d}:59",
                    "FileLength": "0x00000010", "FileName": f"/idea0/2026-12-01/001/{i}[R][@1][0].h264"})
    out += list(bad)
    return out


class RecordTests(unittest.TestCase):
    def login(self, f):
        s = DvripSession("127.0.0.1", PW, port=f.port)
        s.login()
        return s

    def test_no_sd_card(self):
        for storage in ([], [{"Partition": [{"TotalSpace": "0x0"}]}]):
            f = Fake(password=PW, storage=storage)
            s = self.login(f)
            self.assertEqual(rec.storage_status(s).state, dvrip.NO_SD_CARD)
            with self.assertRaises(DvripError) as cm:
                rec.list_day(s, date(2026, 12, 1))
            self.assertEqual(cm.exception.kind, dvrip.NO_SD_CARD)
            s.logout()
            f.close()

    def test_paging_dedupe_and_hostile_names(self):
        bad = [{"BeginTime": "2026-12-01 23:00:00", "EndTime": "2026-12-01 23:01:00", "FileName": "../../x"},
               {"BeginTime": "2026-12-01 23:02:00", "EndTime": "2026-12-01 23:03:00", "FileName": "a\x00b"},
               {"BeginTime": "lixo", "EndTime": "2026-12-01 23:03:00", "FileName": "/ok"},
               {"BeginTime": "2026-12-01 23:05:00", "EndTime": "2026-12-01 23:04:00", "FileName": "/rev"},
               "nao-e-dict"]
        f = Fake(password=PW, files=files(150, bad))
        s = self.login(f)
        got = rec.list_day(s, date(2026, 12, 1))
        tokens = [r.token for r in got]
        self.assertEqual(len(tokens), len(set(tokens)))
        self.assertEqual(len(got), 151)  # 150 + "../../x" (token opaco, valido)
        hostile = [r for r in got if r.token == "../../x"][0]
        self.assertEqual(hostile.local_basename(), "dvr_ch0_20261201_230000-230100")
        self.assertNotIn("../", repr(hostile))
        s.logout()
        f.close()

    def test_no_progress_page_stops(self):
        f = Fake(password=PW, files=files(64), repeat_page=True)
        s = self.login(f)
        got = rec.list_day(s, date(2026, 12, 1))
        self.assertEqual(len(got), 64)
        self.assertLessEqual(f.queries, 3)
        s.logout()
        f.close()

    def _play(self, codec, mode, chunk):
        stream, aus = h264_stream(12, codec=codec)
        f = Fake(password=PW, stream=stream, chunk=chunk,
                 files=files(1))
        s = self.login(f)
        r = rec.list_day(s, date(2026, 12, 1))[0]
        got, codecs, states = [], [], []
        with tempfile.TemporaryDirectory() as d:
            pb = rec.Playback(s, r, mode=mode, save_dir=d,
                              on_codec=codecs.append,
                              on_access_unit=lambda n, p: got.append((n, p, pb.is_keyframe(n))),
                              on_state=lambda k, m: states.append(k))
            pb.start()
            pb.join(10)
            self.assertFalse(pb.alive)
            self.assertEqual(states[-1], rec.PLAYBACK_DONE, states)
            self.assertEqual([g[0] for g in got], aus)
            self.assertEqual([g[2] for g in got], [True] + [False] * 11)
            self.assertEqual(got[1][1], 40000)
            self.assertEqual(codecs, ["h264" if codec == 2 else "hevc"])
            ext = ".h264" if codec == 2 else ".h265"
            self.assertTrue(pb.saved_path.endswith(ext))
            self.assertEqual(os.path.dirname(pb.saved_path), d)
            with open(pb.saved_path, "rb") as fh:
                self.assertEqual(fh.read(), b"".join(b"\x00\x00\x00\x01" + n for a in aus for n in a))
            self.assertEqual(os.listdir(d), [os.path.basename(pb.saved_path)])
        self.assertEqual(f.plays, ["Start" if mode == rec.PLAY else "DownloadStart",
                                   "Stop" if mode == rec.PLAY else "DownloadStop"])
        s.logout()
        f.close()

    def test_playback_h264_play_split_packets(self):
        t = time.monotonic()
        self._play(2, rec.PLAY, 7)
        self.assertGreater(time.monotonic() - t, 0.35)  # 12 quadros a 25 fps

    def test_download_h265(self):
        self._play(3, rec.DOWNLOAD, 1000)

    def test_stop_removes_partial(self):
        stream, _ = h264_stream(400)
        f = Fake(password=PW, stream=stream, chunk=500, files=files(1))
        s = self.login(f)
        r = rec.list_day(s, date(2026, 12, 1))[0]
        with tempfile.TemporaryDirectory() as d:
            pb = rec.Playback(s, r, mode=rec.PLAY, save_dir=d)
            pb.start()
            time.sleep(0.3)
            pb.stop()
            pb.join(5)
            self.assertFalse(pb.alive)
            self.assertEqual(os.listdir(d), [])
        s.logout()
        f.close()

    def test_parser_fuzz_and_resync(self):
        rnd = random.Random(1)
        p = rec.FrameParser()
        for _ in range(300):
            p.feed(bytes(rnd.getrandbits(8) for _ in range(rnd.randint(0, 3000))))
        p = rec.FrameParser()
        stream, aus = h264_stream(5)
        fake = b"\x00\x00\x01\xfd" + (0xFFFFFFF0).to_bytes(4, "little")
        frames = []
        for i in range(0, len(fake + stream), 3):
            frames += p.feed((fake + stream)[i:i + 3])
        self.assertEqual([fr.nals for fr in frames], aus)


class ReviewTests(unittest.TestCase):
    def test_callback_logout_on_offline_no_deadlock(self):
        f = Fake(password=PW)
        holder = {}

        def on_state(kind, msg):
            if kind == dvrip.OFFLINE:
                holder["s"].logout()
        s = DvripSession("127.0.0.1", PW, port=f.port, on_state=on_state)
        holder["s"] = s
        s.login()
        s._sock.shutdown(socket.SHUT_RD)
        t = time.monotonic()
        with self.assertRaises(DvripError):
            dvrip_ptz.DvripPtz(s).start(dvrip_ptz.UP)
        self.assertLess(time.monotonic() - t, 2)
        f.close()

    def test_stop_on_stalled_stream_is_fast(self):
        stream, _ = h264_stream(50)
        f = Fake(password=PW, stream=stream, chunk=300, files=files(1), stall=True)
        s = DvripSession("127.0.0.1", PW, port=f.port)
        s.login()
        r = rec.list_day(s, date(2026, 12, 1))[0]
        with tempfile.TemporaryDirectory() as d:
            pb = rec.Playback(s, r, mode=rec.DOWNLOAD, save_dir=d)
            pb.start()
            time.sleep(0.5)
            t = time.monotonic()
            pb.stop()
            pb.join(5)
            self.assertLess(time.monotonic() - t, 2)
            self.assertFalse(pb.alive)
            self.assertEqual(os.listdir(d), [])
        s.logout()
        f.close()

    def test_storage_unreadable_is_unknown(self):
        for st in ([{"Partition": [{"TotalSpace": "12 GB"}]}], [{"Partition": [{}]}], ["x"]):
            f = Fake(password=PW, storage=st, files=files(2))
            s = DvripSession("127.0.0.1", PW, port=f.port)
            s.login()
            self.assertEqual(rec.storage_status(s).state, rec.SD_UNKNOWN)
            self.assertEqual(len(rec.list_day(s, date(2026, 12, 1))), 2)
            s.logout()
            f.close()

    def test_concurrent_login_same_password_sent_once(self):
        import threading
        pw = "concorrente-123"
        f = Fake(password=pw, login_mode="slow")
        errs = []
        a = DvripSession("127.0.0.1", pw, port=f.port)
        b = DvripSession("127.0.0.1", pw, port=f.port)
        ta = threading.Thread(target=a.login)
        ta.start()
        time.sleep(0.2)
        try:
            b.login()
        except DvripError as e:
            errs.append(e.kind)
        ta.join(5)
        self.assertEqual(errs, [dvrip.LOGIN_BUSY])
        self.assertEqual(f.logins, 1)
        self.assertTrue(a.logged_in)
        a.logout()
        f.close()


if __name__ == "__main__":
    unittest.main(verbosity=1)
