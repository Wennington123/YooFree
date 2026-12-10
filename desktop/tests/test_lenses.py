"""Camera multi-lente (ChannelNum > 1): um quadro por canal, contra o servidor
DVRIP falso (127.0.0.1). Cofre em memoria e config em pasta temporaria: nada
toca o Keychain nem a configuracao real."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["YOOFREE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="yoofree-cfg-")

import keyring  # noqa: E402
from keyring.backend import KeyringBackend  # noqa: E402


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.data = {}

    def get_password(self, service, user):
        return self.data.get((service, user))

    def set_password(self, service, user, password):
        self.data[(service, user)] = password

    def delete_password(self, service, user):
        self.data.pop((service, user))


MEMORY = MemoryKeyring()
keyring.set_keyring(MEMORY)

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from fake_dvrip import Fake, sofia, sofia_frames  # noqa: E402
from media import sample  # noqa: E402
from test_dvrip import closed_port  # noqa: E402
from yoofree import ui, vault  # noqa: E402
from yoofree.cameras import Camera, CameraStore  # noqa: E402
from yoofree import dvrip  # noqa: E402
from yoofree.dvrip import PROFILE_DVRIP, DvripError, DvripSession  # noqa: E402
from yoofree.dvrip_live import DvripLiveClient  # noqa: E402
from yoofree.rtsp import AUTH_FAILED, FATAL, LIVE, PROFILE_RTSP  # noqa: E402
from yoofree.ui_dvrip import RecordsDialog  # noqa: E402

vault.trust_backend_for_tests(MemoryKeyring)
assert type(vault._backend()) is MemoryKeyring  # nunca o cofre real

DvripLiveClient.MAX_BACKOFF = 1
APP = QApplication.instance() or QApplication([])
PW = "Lente-certa-123"
WRONG = "lente-errada"
H264 = sofia_frames(sample("h264"), "h264")


def pump(cond, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    APP.processEvents()
    return cond()


def settle(secs):
    pump(lambda: False, secs)


def wrong_logins(f, pw):
    h = sofia(pw)
    n = 0
    for raw in list(f.raw_seen):
        try:
            body = json.loads(raw.rstrip(b"\x00\n"))
        except ValueError:
            continue
        if isinstance(body, dict) and body.get("PassWord") == h:
            n += 1
    return n


class LensTests(unittest.TestCase):
    def setUp(self):
        MEMORY.data.clear()
        self.dir = tempfile.mkdtemp(prefix="yoofree-lentes-")
        self.windows = []
        self.fakes = []

    def tearDown(self):
        for w in self.windows:
            w.shutdown()
            w.deleteLater()
        APP.processEvents()
        for f in self.fakes:
            f.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    # ------------------------------------------------------------ apoio

    def fake(self, **kw):
        kw.setdefault("password", PW)
        kw.setdefault("live_frames", H264)
        f = Fake(**kw)
        self.fakes.append(f)
        return f

    def save(self, cams, passwords=None):
        store = CameraStore(self.dir)
        store.cameras = cams
        store.save()
        for cam_id, pw in (passwords or {}).items():
            vault.set(cam_id, pw)

    def stored(self):
        store = CameraStore(self.dir)
        return store.load()

    def open(self):
        w = ui.MainWindow(store=CameraStore(self.dir))
        self.windows.append(w)
        return w

    def close(self, w):
        w.shutdown()
        self.windows.remove(w)
        w.deleteLater()
        APP.processEvents()

    @staticmethod
    def cam(f, name="Sala", **kw):
        return Camera(name=name, host="127.0.0.1", port=f.port, profile=PROFILE_DVRIP, **kw)

    @staticmethod
    def other():
        # outra camera na lista: a original ja nasce no substream (sem novo login
        # ao ganhar lentes) e serve para conferir a posicao das lentes
        return Camera(name="Outra", host="127.0.0.1", port=closed_port(), profile=PROFILE_RTSP)

    def dvrip_tiles(self, w):
        return [t for t in w.tiles if t.cam.profile == PROFILE_DVRIP]

    def all_live(self, w, n):
        tiles = self.dvrip_tiles(w)
        return len(tiles) == n and all(t.kind == LIVE for t in tiles)

    # ------------------------------------------------------------ testes

    def test_lenses_created_once_next_to_original(self):
        f = self.fake(channels=3)
        orig = self.cam(f)
        self.save([orig, self.other()], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.all_live(w, 3)), [t.msg for t in w.tiles])
        self.assertEqual([t.cam.label for t in w.tiles],
                         ["Sala", "Sala · lente 2", "Sala · lente 3", "Outra"])
        self.assertEqual([t.cam.channel for t in w.tiles[:3]], [0, 1, 2])
        cams = self.stored()
        self.assertEqual([c.name for c in cams],
                         ["Sala", "Sala · lente 2", "Sala · lente 3", "Outra"])
        self.assertEqual(cams[0].lenses, 3)
        for c in cams[1:3]:
            self.assertEqual(vault.get(c.id), PW)  # copiada pelo cofre
            self.assertEqual((c.host, c.port, c.user), (orig.host, orig.port, orig.user))
        self.assertTrue({0, 1, 2} <= {c[4] for c in f.claims})
        self.assertNotIn(PW, Path(self.dir, "cameras.json").read_text(encoding="utf-8"))
        # reabrir e reconectar nao duplica
        self.close(w)
        w = self.open()
        self.assertTrue(pump(lambda: self.all_live(w, 3)))
        settle(1.0)
        self.assertEqual(len(w.tiles), 4)
        self.assertEqual(len(self.stored()), 4)

    def test_deleted_lens_does_not_come_back(self):
        f = self.fake(channels=3)
        orig = self.cam(f)
        self.save([orig, self.other()], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.all_live(w, 3)))
        lens2, lens3 = w.tiles[1], w.tiles[2]
        w._delete(lens2)
        self.assertIsNone(vault.get(lens2.cam.id))
        self.assertEqual(vault.get(orig.id), PW)       # irmas mantem a senha
        self.assertEqual(vault.get(lens3.cam.id), PW)
        self.close(w)
        w = self.open()
        self.assertTrue(pump(lambda: self.all_live(w, 2)))
        settle(1.5)
        self.assertEqual([t.cam.label for t in w.tiles],
                         ["Sala", "Sala · lente 3", "Outra"])

    def test_password_not_remembered_stays_in_memory(self):
        f = self.fake(channels=2)
        orig = self.cam(f)
        self.save([orig, self.other()])  # sem senha no cofre
        w = self.open()
        tile = w.tiles[0]
        tile.password = PW  # digitada sem "lembrar"
        w._connect(tile)
        self.assertTrue(pump(lambda: self.all_live(w, 2)))
        self.assertEqual(w.tiles[1].password, PW)
        self.assertEqual(MEMORY.data, {})

    def test_no_password_camera(self):
        f = self.fake(channels=2, password="")
        orig = self.cam(f, no_password=True)
        self.save([orig, self.other()])
        w = self.open()
        self.assertTrue(pump(lambda: self.all_live(w, 2)))
        self.assertTrue(w.tiles[1].cam.no_password)
        self.assertEqual(MEMORY.data, {})

    def test_channel_num_capped(self):
        f = self.fake(channels=200)
        orig = self.cam(f)
        self.save([orig, self.other()], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: len(self.dvrip_tiles(w)) == ui.MAX_LENSES))
        settle(0.5)
        self.assertEqual(len(self.dvrip_tiles(w)), ui.MAX_LENSES)
        self.assertEqual(self.stored()[0].lenses, ui.MAX_LENSES)

    def test_refusal_at_startup_costs_one_login(self):
        f = self.fake(channels=3)
        orig = self.cam(f, lenses=3)
        lenses = [self.cam(f, name=f"Sala · lente {ch + 1}", channel=ch) for ch in (1, 2)]
        cams = [orig] + lenses
        self.save(cams, {c.id: WRONG for c in cams})
        w = self.open()
        self.assertTrue(pump(lambda: all(t.kind == AUTH_FAILED for t in w.tiles)),
                        [t.msg for t in w.tiles])
        settle(2.5)  # mais que o backoff: nenhuma irma tenta de novo
        self.assertEqual(f.logins, 1)
        self.assertEqual(wrong_logins(f, WRONG), 1)
        for c in self.stored():
            self.assertTrue(c.auth_failed and c.dvrip_failed)
        # reabrir com a senha ja recusada nao envia nada
        self.close(w)
        w = self.open()
        settle(1.5)
        self.assertEqual(f.logins, 1)
        self.assertTrue(all(t.kind == AUTH_FAILED for t in w.tiles))

        # corrigir a senha em uma lente vale para as irmas
        class Stub:
            DELETE = 2

            def __init__(self, parent, cam, **_kw):
                self.result_cam = replace(cam, auth_failed=False, dvrip_failed=False)
                self.new_password = PW
                self.remember = True

            def exec(self):
                return QDialog.Accepted

        w._select(w.tiles[1])
        old = ui.CameraDialog
        ui.CameraDialog = Stub
        try:
            w._edit_selected()
        finally:
            ui.CameraDialog = old
        self.assertTrue(pump(lambda: self.all_live(w, 3)), [t.msg for t in w.tiles])
        self.assertEqual(wrong_logins(f, WRONG), 1)
        self.assertEqual(f.logins, 4)  # 1 recusado + 1 por lente
        for c in self.stored():
            self.assertFalse(c.auth_failed or c.dvrip_failed)
            self.assertEqual(vault.get(c.id), PW)

    def test_refusal_in_one_lens_stops_live_siblings(self):
        f = self.fake(channels=3)
        orig = self.cam(f)
        self.save([orig, self.other()], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.all_live(w, 3)))
        before = f.logins
        f.hash = sofia("trocada-na-camera")
        lens3 = w.tiles[2]
        w._disconnect(lens3)
        w._connect(lens3)
        self.assertTrue(pump(lambda: all(t.kind == AUTH_FAILED for t in self.dvrip_tiles(w))),
                        [t.msg for t in w.tiles])
        settle(2.5)
        self.assertEqual(f.logins, before + 1)
        self.assertFalse(any(t.session.started for t in self.dvrip_tiles(w)))
        for c in self.stored()[:3]:
            self.assertTrue(c.auth_failed and c.dvrip_failed)
        self.assertEqual(vault.get(orig.id), PW)  # bloquear nao apaga senha

    def test_waiting_siblings_released_when_leader_deleted(self):
        port = closed_port()
        orig = Camera(name="Sala", host="127.0.0.1", port=port, profile=PROFILE_DVRIP, lenses=2)
        lens = replace(orig, name="Sala · lente 2", channel=1, lenses=0, id="lente2")
        self.save([orig, lens], {orig.id: PW, lens.id: PW})
        w = self.open()
        leader, waiter = w.tiles
        self.assertIs(waiter.waiting, leader)
        self.assertFalse(waiter.session.started)
        settle(0.5)
        w._delete(leader)
        self.assertIsNone(waiter.waiting)
        self.assertIn("não conectou", waiter.msg)
        self.assertFalse(waiter.session.started)
        self.assertEqual(vault.get(lens.id), PW)

    def test_camera_refusing_extra_sessions(self):
        f = self.fake(channels=3, max_sessions=1)
        orig = self.cam(f)
        self.save([orig, self.other()], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: len(self.dvrip_tiles(w)) == 3
                             and [t.kind for t in w.tiles[:3]] == [LIVE, FATAL, FATAL]),
                        [t.msg for t in w.tiles])
        self.assertIn("limite de", w.tiles[1].msg)
        logins = f.logins
        settle(3.0)  # sem laco de login
        self.assertEqual(f.logins, logins)
        self.assertEqual(f.busy_refusals, 2)
        for c in self.stored()[:3]:
            self.assertFalse(c.auth_failed or c.dvrip_failed)

    def test_single_camera_switches_stream_then_lenses_follow(self):
        # sozinha na grade a original esta no Main; com lentes ela vai ao Extra1
        # (novo login) e as lentes esperam ela voltar antes de logar
        f = self.fake(channels=3)
        orig = self.cam(f)
        self.save([orig], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.all_live(w, 3)), [t.msg for t in w.tiles])
        settle(1.0)
        self.assertTrue(self.all_live(w, 3))
        self.assertEqual(f.logins, 4)  # Main, Extra1, lente 2, lente 3
        self.assertEqual(self.stored()[0].lenses, 3)

    def test_account_in_use_is_not_terminal_nor_retried(self):
        f = self.fake(login_mode=212)
        s = DvripSession("127.0.0.1", "pw-212", port=f.port)
        with self.assertRaises(DvripError) as cm:
            s.login()
        self.assertEqual(cm.exception.kind, dvrip.ALREADY_LOGGED_IN)
        self.assertNotIn(dvrip.ALREADY_LOGGED_IN, dvrip.DVRIP_TERMINAL_KINDS)
        states = []
        c = DvripLiveClient("127.0.0.1", port=f.port, password="pw-212-live",
                            on_state=lambda k, m: states.append((k, m)))
        c.start()
        self.assertTrue(pump(lambda: not c.alive))
        settle(2.0)
        self.assertEqual(states[-1][0], FATAL)
        self.assertIn("limite de", states[-1][1])
        self.assertEqual(f.logins, 2)  # um da sessao, um do cliente: sem repeticao

    def test_ptz_and_records_use_lens_channel(self):
        f = self.fake(channels=3)
        orig = self.cam(f)
        self.save([orig, self.other()], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.all_live(w, 3)))
        self.assertIn(("Start", 2), f.monitor_channels)
        lens3 = w.tiles[2]
        link = w._link_for(lens3)
        link.run(lambda s, ptz: ptz.start("up", 4))
        self.assertTrue(pump(lambda: f.ptz))
        self.assertEqual(f.ptz[0]["Parameter"]["Channel"], 2)
        dlg = RecordsDialog(w, link, lens3.cam.label, Path(self.dir))
        dlg.search()
        self.assertTrue(pump(lambda: f.query_channels))
        self.assertEqual(f.query_channels[0], 2)
        dlg.done(0)


if __name__ == "__main__":
    unittest.main()
