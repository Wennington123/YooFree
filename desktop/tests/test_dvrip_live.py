"""Video ao vivo DVRIP contra o servidor falso (127.0.0.1)."""
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import av  # noqa: E402
from fake_dvrip import Fake, sofia, sofia_frames  # noqa: E402
from media import sample  # noqa: E402
from test_dvrip import Leak, closed_port  # noqa: E402
from yoofree import dvrip  # noqa: E402
from yoofree.dvrip import DvripSession  # noqa: E402
from yoofree.dvrip_live import EXTRA, MAIN, DvripLiveClient  # noqa: E402
from yoofree.hevc import HevcDepacketizer  # noqa: E402
from yoofree.rtsp import AUTH_FAILED, FATAL, LIVE, NEED_PASSWORD, RECONNECTING  # noqa: E402

PW = "S3nh@-ao-vivo-123"
H264 = sofia_frames(sample("h264"), "h264")
H265 = sofia_frames(sample("hevc"), "hevc")

DvripLiveClient.STALL_SECS = 1.5
DvripLiveClient.MAX_BACKOFF = 1
DvripLiveClient.CLAIM_TIMEOUT = 1.0
MODE = "main" if os.environ.get("FAKE_MAIN_CLAIM", "ok") == "ok" else "data"
print("modo esperado:", MODE)


def claimed(f, mode=None):
    return [c[1] for c in f.claims if c[3] == (mode or MODE)]


def wait_until(cond, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


class Run:
    def __init__(self, fake, pw=PW, stream=MAIN, allow_empty=False, port=None, leak=None):
        self.states, self.aus, self.codecs = [], [], []
        self.leak = leak or Leak()
        self.lock = threading.Lock()

        def on_state(kind, msg):
            self.states.append(kind)
            self.leak.on_state(kind, msg)

        def on_au(nals, pts):
            with self.lock:
                self.aus.append((nals, pts))

        self.c = DvripLiveClient("127.0.0.1", port=port or fake.port, stream=stream, password=pw,
                                 allow_empty=allow_empty, on_state=on_state,
                                 on_access_unit=on_au, on_codec=self.codecs.append, name="t")
        self.c.start()

    def stop(self):
        self.c.stop()
        self.c.join(5)

    def decoded(self, codec):
        ctx = av.CodecContext.create(codec, "r")
        n = 0
        with self.lock:
            aus = list(self.aus)
        for nals, _ in aus:
            for pkt in ctx.parse(HevcDepacketizer.annexb(nals)):
                n += len(ctx.decode(pkt))
        return n


class LiveTests(unittest.TestCase):
    def check_decodes(self, frames, codec):
        f = Fake(password=PW, live_frames=frames)
        r = Run(f)
        self.assertTrue(wait_until(lambda: len(r.aus) >= 40))
        self.assertEqual(r.states[-1], LIVE)
        self.assertEqual(r.c.codec, codec)
        self.assertEqual(r.codecs, [codec])
        self.assertTrue(r.c.is_keyframe(r.aus[0][0]))
        pts = [p for _, p in r.aus]
        self.assertEqual(pts, sorted(set(pts)))
        n = r.decoded(codec)
        self.assertGreater(n, 20, "decoder nao produziu quadros")
        r.stop()
        self.assertFalse(r.c.alive)
        self.assertEqual(f.logins, 1)
        self.assertIn(("Stop", MAIN), f.monitor)
        self.assertEqual(f.logouts, 1)
        self.assertEqual(f.claims[0][2], "0x0000002A")  # claim leva so o SessionID
        r.leak.assert_clean(self, PW)
        f.close()
        return n

    def test_h264_live_decodes(self):
        print("\n  h264 quadros decodificados:", self.check_decodes(H264, "h264"))

    def test_hevc_live_decodes(self):
        print("\n  hevc quadros decodificados:", self.check_decodes(H265, "hevc"))

    def test_wrong_password_sent_once(self):
        f = Fake(password="outra", live_frames=H264)
        r = Run(f)
        self.assertTrue(wait_until(lambda: not r.c.alive))
        time.sleep(2.5)
        self.assertEqual(r.states[-1], AUTH_FAILED)
        self.assertEqual(f.logins, 1)
        self.assertEqual(f.claims, [])
        r2 = Run(f)  # outro cliente no mesmo processo: nem toca a rede
        self.assertTrue(wait_until(lambda: not r2.c.alive))
        self.assertEqual(r2.states[-1], AUTH_FAILED)
        self.assertEqual(f.logins, 1)
        r.leak.assert_clean(self, PW)
        f.close()

    def test_uncertain_login_unproven_stops(self):
        for mode in ("drop", "garbage", "nosid", 101):
            f = Fake(password=PW, login_mode=mode, live_frames=H264)
            r = Run(f, pw=PW + str(mode))
            self.assertTrue(wait_until(lambda: not r.c.alive), mode)
            time.sleep(1.5)
            self.assertEqual(f.logins, 1, mode)
            self.assertEqual(r.states[-1], FATAL, mode)
            self.assertNotIn(RECONNECTING, r.states, mode)
            f.close()

    def test_unexpected_error_stops_with_fatal(self):
        f = Fake(password=PW, live_frames=H264)
        orig = DvripLiveClient._attempt

        def boom(self):
            raise ValueError("bug")

        DvripLiveClient._attempt = boom
        try:
            r = Run(f)
            self.assertTrue(wait_until(lambda: not r.c.alive))
        finally:
            DvripLiveClient._attempt = orig
        self.assertEqual(r.states, [FATAL])
        f.close()

    def test_closed_port_retries_without_login(self):
        port = closed_port()
        f = Fake(password=PW)
        r = Run(f, port=port)
        self.assertTrue(wait_until(lambda: r.states.count(RECONNECTING) >= 2, 5))
        self.assertTrue(r.c.alive)
        r.stop()
        self.assertEqual(f.logins, 0)
        f.close()

    def test_proven_reconnects_after_data_drop(self):
        f = Fake(password=PW, live_frames=H265, live_drop_after=8)
        r = Run(f)
        self.assertTrue(wait_until(lambda: f.logins >= 3, 8))
        self.assertTrue(wait_until(lambda: r.states[-1] == LIVE))
        pts = [p for _, p in r.aus]
        self.assertEqual(pts, sorted(set(pts)), "pts tem que crescer entre reconexoes")
        r.stop()
        self.assertNotIn(FATAL, r.states)
        f.close()

    def test_proven_then_rejected_stops(self):
        f = Fake(password=PW, live_frames=H264, live_drop_after=8, login_script=["ok", 203])
        r = Run(f)
        self.assertTrue(wait_until(lambda: not r.c.alive, 8))
        time.sleep(2.5)
        self.assertEqual(f.logins, 2)
        self.assertEqual(r.states[-1], AUTH_FAILED)
        f.close()

    def test_proven_then_drop_in_login_retries(self):
        f = Fake(password=PW, live_frames=H264, live_drop_after=8, login_script=["ok", "drop"])
        r = Run(f)
        self.assertTrue(wait_until(lambda: f.logins >= 3 and r.states[-1] == LIVE, 10))
        r.stop()
        self.assertNotIn(FATAL, r.states)
        f.close()

    def test_stall_reconnects(self):
        f = Fake(password=PW, live_frames=H264, live_stall_after=10)
        r = Run(f)
        self.assertTrue(wait_until(lambda: f.logins >= 2, 8))
        self.assertIn(RECONNECTING, r.states)
        r.stop()
        f.close()

    def test_extra_refused_falls_back_to_main(self):
        f = Fake(password=PW, live_frames=H264, live_refuse={"Extra1"})
        r = Run(f, stream=EXTRA)
        self.assertTrue(wait_until(lambda: r.states and r.states[-1] == LIVE and len(r.aus) > 20))
        self.assertEqual(r.c.stream, MAIN)
        self.assertEqual(claimed(f), [EXTRA, MAIN])
        self.assertEqual(f.logins, 1)
        self.assertGreater(r.decoded("h264"), 10)
        r.stop()
        f.close()

    def test_extra_mute_falls_back_to_main(self):
        f = Fake(password=PW, live_frames=H264, live_mute={"Extra1"})
        r = Run(f, stream=EXTRA)
        self.assertTrue(wait_until(lambda: r.states and r.states[-1] == LIVE, 8))
        self.assertEqual(r.c.stream, MAIN)
        self.assertEqual(f.logins, 2)
        r.stop()
        f.close()

    def test_extra_ok_stays_extra(self):
        f = Fake(password=PW, live_frames=H264)
        r = Run(f, stream=EXTRA)
        self.assertTrue(wait_until(lambda: len(r.aus) > 10))
        self.assertEqual(r.c.stream, EXTRA)
        self.assertEqual(claimed(f), [EXTRA])
        r.stop()
        f.close()

    def test_main_refused_no_loop(self):
        f = Fake(password=PW, live_frames=H264, live_refuse={"Main"})
        r = Run(f)
        self.assertTrue(wait_until(lambda: not r.c.alive))
        time.sleep(2.0)
        self.assertEqual(r.states[-1], FATAL)
        self.assertEqual(f.logins, 1)
        f.close()

    def test_claim_silent_main_stops(self):
        f = Fake(password=PW, live_frames=H264, claim_silent=True)
        r = Run(f)
        self.assertTrue(wait_until(lambda: not r.c.alive, 15))
        self.assertEqual(r.states[-1], FATAL)
        # principal mudo derruba a sessao; 2o login so com a senha ja aceita
        self.assertEqual(f.logins, 2)
        f.close()

    def test_empty_password_needs_flag(self):
        f = Fake(password="", live_frames=H264)
        r = Run(f, pw="")
        self.assertTrue(wait_until(lambda: not r.c.alive))
        self.assertEqual(r.states[-1], NEED_PASSWORD)
        self.assertEqual((f.logins, f.connections), (0, 0))
        f.close()

    def test_empty_password_with_flag(self):
        f = Fake(password="", live_frames=H264)
        r = Run(f, pw="", allow_empty=True)
        self.assertTrue(wait_until(lambda: len(r.aus) > 5))
        self.assertEqual(f.logins, 1)
        r.stop()
        f.close()
        self.assertEqual(sofia(""), dvrip.sofia_hash(""))
        g = Fake(password="tem-senha", live_frames=H264)
        bad = Run(g, pw="", allow_empty=True)
        self.assertTrue(wait_until(lambda: not bad.c.alive))
        bad2 = Run(g, pw="", allow_empty=True)
        self.assertTrue(wait_until(lambda: not bad2.c.alive))
        time.sleep(1.5)
        self.assertEqual(g.logins, 1)
        self.assertEqual((bad.states[-1], bad2.states[-1]), (AUTH_FAILED, AUTH_FAILED))
        g.close()

    def test_login_busy_recovers(self):
        pw = "ocupado-456"
        f = Fake(password=pw, login_mode="slow", live_frames=H264)
        a = DvripSession("127.0.0.1", pw, port=f.port)
        t = threading.Thread(target=a.login)
        t.start()
        time.sleep(0.2)
        r = Run(f, pw=pw)
        self.assertTrue(wait_until(lambda: r.states and r.states[-1] == LIVE, 8))
        t.join(5)
        self.assertEqual(f.logins, 2)
        r.stop()
        a.logout()
        f.close()

    def test_login_busy_then_uncertain_never_resends(self):
        pw = "ocupado-incerto-789"
        f = Fake(password=pw, login_script=["slowdrop"], live_frames=H264)
        a = DvripSession("127.0.0.1", pw, port=f.port)
        errs = []
        t = threading.Thread(target=lambda: errs.append(self._login_err(a)))
        t.start()
        time.sleep(0.2)
        r = Run(f, pw=pw)
        self.assertTrue(wait_until(lambda: not r.c.alive, 8))
        t.join(5)
        time.sleep(1.5)
        self.assertEqual(errs, [dvrip.AUTH_UNKNOWN])
        self.assertEqual(f.logins, 1)
        self.assertEqual(r.states[-1], FATAL)
        self.assertNotIn(LIVE, r.states)
        # depois de um login aceito a marca some (reconexao manual volta a valer)
        b = DvripSession("127.0.0.1", pw, port=f.port)
        b.login()
        self.assertFalse(b.last_login_uncertain())
        b.logout()
        f.close()

    @staticmethod
    def _login_err(s):
        try:
            s.login()
        except dvrip.DvripError as e:
            return e.kind
        return None

    # ------------------------------------------- modo socket principal

    def test_main_first_keepalive_keeps_media(self):
        f = Fake(password=PW, live_frames=H264, alive=5, main_claim="ok")
        r = Run(f)
        self.assertTrue(wait_until(lambda: f.keepalives >= 1, 8))
        n = len(r.aus)
        self.assertTrue(wait_until(lambda: len(r.aus) > n + 20, 3))
        self.assertTrue(wait_until(lambda: f.keepalives >= 2, 8))
        self.assertEqual((f.logins, f.connections, f.main_mode_starts), (1, 1, 1))
        self.assertEqual(claimed(f, "data"), [])
        self.assertNotIn(RECONNECTING, r.states)
        self.assertGreater(r.decoded("h264"), 100)
        r.stop()
        self.assertIn(("Stop", MAIN), f.monitor)
        self.assertEqual(f.logouts, 1)
        r.leak.assert_clean(self, PW)
        f.close()

    def test_main_without_start_reply(self):
        f = Fake(password=PW, live_frames=H265, main_claim="ok", main_start_reply=False)
        r = Run(f)
        self.assertTrue(wait_until(lambda: len(r.aus) > 20))
        self.assertEqual((f.logins, f.connections), (1, 1))
        r.stop()
        f.close()

    def test_main_claim_refused_data_same_login(self):
        f = Fake(password=PW, live_frames=H264, main_claim="refuse")
        r = Run(f)
        self.assertTrue(wait_until(lambda: len(r.aus) > 20))
        self.assertEqual(f.logins, 1)
        self.assertEqual([c[3] for c in f.claims], ["main", "data"])
        r.stop()
        f.close()

    def test_main_start_refused_data_same_login(self):
        f = Fake(password=PW, live_frames=H264, main_claim="ok", main_start_reply="refuse", alive=5)
        r = Run(f)
        self.assertTrue(wait_until(lambda: len(r.aus) > 20))
        self.assertEqual(f.logins, 1)
        self.assertEqual(claimed(f, "data"), [MAIN])
        k = f.keepalives
        self.assertTrue(wait_until(lambda: f.keepalives > k, 8))  # keepalive da sessao voltou
        r.stop()
        f.close()

    def test_main_silent_then_data_with_proven_login(self):
        f = Fake(password=PW, live_frames=H264, main_claim="silent")
        r = Run(f)
        self.assertTrue(wait_until(lambda: len(r.aus) > 20, 10))
        self.assertEqual(f.logins, 2)
        self.assertEqual(claimed(f, "data"), [MAIN])
        r.stop()
        f.close()

    def test_main_mute_then_data(self):
        f = Fake(password=PW, live_frames=H264, main_claim="mute")
        r = Run(f)
        self.assertTrue(wait_until(lambda: len(r.aus) > 20, 10))
        self.assertEqual(f.logins, 2)
        r.stop()
        f.close()

    def test_fallback_relogin_rejected_stops(self):
        f = Fake(password=PW, live_frames=H264, main_claim="silent", login_script=["ok", 203])
        r = Run(f)
        self.assertTrue(wait_until(lambda: not r.c.alive, 10))
        time.sleep(2)
        self.assertEqual(f.logins, 2)
        self.assertEqual(r.states[-1], AUTH_FAILED)
        f.close()

    def test_fallback_never_before_proven(self):
        f = Fake(password=PW + "x", live_frames=H264, main_claim="silent")
        r = Run(f)
        self.assertTrue(wait_until(lambda: not r.c.alive))
        time.sleep(2)
        self.assertEqual((f.logins, f.claims), (1, []))
        f.close()

    def test_stop_is_quick(self):
        f = Fake(password=PW, live_frames=H264)
        r = Run(f)
        self.assertTrue(wait_until(lambda: len(r.aus) > 5))
        t0 = time.time()
        r.c.stop()
        self.assertLess(time.time() - t0, 0.1)
        r.c.join(5)
        self.assertFalse(r.c.alive)
        n = len(r.aus)
        time.sleep(0.3)
        self.assertEqual(len(r.aus), n)
        f.close()


if __name__ == "__main__":
    unittest.main(verbosity=1)
