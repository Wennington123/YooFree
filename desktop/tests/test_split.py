"""Camera de duas lentes que manda as duas imagens empilhadas num canal so
(quadro mais alto que largo): vira dois quadros, metade de cima e de baixo.
Servidor DVRIP falso, cofre em memoria e config em pasta temporaria."""
import os
import shutil
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_lenses import MEMORY, PW, WRONG, pump, settle, wrong_logins  # noqa: E402

from PySide6.QtGui import QImage  # noqa: E402

from fake_dvrip import Fake, sofia_frames  # noqa: E402
from media import sample  # noqa: E402
from test_dvrip import closed_port  # noqa: E402
from yoofree import ui, vault  # noqa: E402
from yoofree.cameras import Camera, CameraStore  # noqa: E402
from yoofree.dvrip import PROFILE_DVRIP  # noqa: E402
from yoofree.rtsp import AUTH_FAILED, LIVE, PROFILE_RTSP  # noqa: E402
from yoofree.ui_dvrip import RecordsDialog  # noqa: E402

APP = ui.QApplication.instance()
TALL = sofia_frames(sample("h264", width=320, height=360), "h264")  # ~8:9
WIDE = sofia_frames(sample("h264"), "h264")


class SplitTests(unittest.TestCase):
    def setUp(self):
        MEMORY.data.clear()
        self.dir = tempfile.mkdtemp(prefix="yoofree-split-")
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

    def fake(self, **kw):
        kw.setdefault("password", PW)
        kw.setdefault("live_frames", TALL)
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
        return CameraStore(self.dir).load()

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
    def cam(f, name="Entrada", **kw):
        return Camera(name=name, host="127.0.0.1", port=f.port, profile=PROFILE_DVRIP, **kw)

    @staticmethod
    def other():
        return Camera(name="Outra", host="127.0.0.1", port=closed_port(), profile=PROFILE_RTSP)

    def dvrip(self, w):
        return [t for t in w.tiles if t.cam.profile == PROFILE_DVRIP]

    def showing(self, w, n):
        tiles = self.dvrip(w)
        return len(tiles) == n and all(t.kind == LIVE and t.video.image is not None
                                       for t in tiles)

    # ------------------------------------------------------------ testes

    def test_tall_video_splits_once(self):
        f = self.fake()
        orig = self.cam(f)
        self.save([orig, self.other()], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.showing(w, 2), 12), [t.msg for t in w.tiles])
        top, bottom = w.tiles[:2]
        self.assertEqual(bottom.cam.label, "Entrada · inferior")
        self.assertEqual([t.cam.label for t in w.tiles][2], "Outra")
        self.assertTrue(pump(lambda: top.video.image.height() < top.video.image.width()))
        self.assertTrue(pump(lambda: bottom.video.image.height() < bottom.video.image.width()))
        cams = self.stored()
        self.assertEqual([c.split for c in cams], ["top", "bottom", ""])
        self.assertEqual([c.channel for c in cams[:2]], [0, 0])
        self.assertNotEqual(cams[0].id, cams[1].id)
        self.assertEqual(vault.get(cams[1].id), PW)  # copiada pelo cofre
        self.assertNotIn(PW, Path(self.dir, "cameras.json").read_text(encoding="utf-8"))
        # foto do quadro: so a metade
        shots = Path(self.dir, "fotos")
        w.out_dir = shots
        w._snapshot(top)
        photo = QImage(str(next(shots.iterdir())))
        self.assertEqual((photo.width(), photo.height()), (320, 180))
        # reabrir nao divide de novo
        self.close(w)
        w = self.open()
        self.assertTrue(pump(lambda: self.showing(w, 2), 12))
        settle(1.0)
        self.assertEqual(len(w.tiles), 3)
        self.assertEqual(len(self.stored()), 3)

    def test_wide_video_is_not_split(self):
        f = self.fake(live_frames=WIDE)
        orig = self.cam(f)
        self.save([orig, self.other()], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.showing(w, 1), 12))
        settle(0.5)
        self.assertEqual(len(w.tiles), 2)
        self.assertEqual(self.stored()[0].split, "")

    def test_deleted_half_does_not_come_back(self):
        f = self.fake()
        orig = self.cam(f)
        self.save([orig, self.other()], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.showing(w, 2), 12))
        w._delete(w.tiles[1])
        self.close(w)
        w = self.open()
        self.assertTrue(pump(lambda: self.showing(w, 1), 12))
        settle(1.0)
        self.assertEqual([t.cam.label for t in w.tiles], ["Entrada", "Outra"])
        self.assertEqual(w.tiles[0].cam.split, "top")

    def test_bottom_without_top_creates_no_lenses(self):
        f = self.fake(channels=2)
        orig = self.cam(f, split="top")
        bottom = replace(orig, id="baixo", name="Entrada · inferior", split="bottom")
        self.save([bottom, self.other()], {bottom.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.showing(w, 1), 12))
        settle(1.0)
        self.assertEqual(len(w.tiles), 2)

    def test_join_keeps_top_and_stays_joined(self):
        f = self.fake()
        orig = self.cam(f)
        self.save([orig, self.other()], {orig.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.showing(w, 2), 12))
        bottom_id = w.tiles[1].cam.id
        w._join(w.tiles[1])  # clicado no de baixo: fica o de cima, original
        self.assertEqual([t.cam.id for t in w.tiles][:1], [orig.id])
        self.assertEqual(len(w.tiles), 2)
        self.assertIsNone(vault.get(bottom_id))
        self.assertEqual(vault.get(orig.id), PW)
        self.assertTrue(pump(lambda: w.tiles[0].video.image.height() == 360))
        self.close(w)
        w = self.open()
        self.assertTrue(pump(lambda: self.showing(w, 1), 12))
        settle(1.0)
        self.assertEqual(len(w.tiles), 2)
        self.assertEqual(self.stored()[0].split, "off")
        # separar pelo menu (falso negativo) volta a dois quadros
        w._split(w.tiles[0])
        self.assertTrue(pump(lambda: self.showing(w, 2), 12))
        self.assertEqual([c.split for c in self.stored()][:2], ["top", "bottom"])

    def test_wrong_password_costs_one_login(self):
        f = self.fake()
        orig = self.cam(f, split="top")
        bottom = replace(orig, id="baixo", name="Entrada · inferior", split="bottom")
        self.save([orig, bottom], {orig.id: WRONG, bottom.id: WRONG})
        w = self.open()
        self.assertTrue(pump(lambda: all(t.kind == AUTH_FAILED for t in w.tiles)),
                        [t.msg for t in w.tiles])
        settle(2.5)
        self.assertEqual(f.logins, 1)
        self.assertEqual(wrong_logins(f, WRONG), 1)
        self.assertTrue(all(c.auth_failed for c in self.stored()))

    def test_lens_channel_with_split_ptz_and_records(self):
        f = self.fake(channels=2)
        orig = self.cam(f, lenses=2, split="off")
        lens = replace(orig, id="lente2", name="Porta · lente 2", channel=1, lenses=0, split="")
        self.save([orig, lens, self.other()], {orig.id: PW, lens.id: PW})
        w = self.open()
        self.assertTrue(pump(lambda: self.showing(w, 3), 12), [t.msg for t in w.tiles])
        twin = w.tiles[2]
        self.assertEqual((twin.cam.label, twin.cam.channel, twin.cam.split),
                         ("Porta · lente 2 · inferior", 1, "bottom"))
        self.assertEqual(w.tiles[1].cam.split, "top")
        settle(1.0)
        self.assertEqual(len(w.tiles), 4)  # nem lente nova nem outro gemeo
        link = w._link_for(twin)
        link.run(lambda s, ptz: ptz.start("up", 4))
        self.assertTrue(pump(lambda: f.ptz))
        self.assertEqual(f.ptz[0]["Parameter"]["Channel"], 1)
        dlg = RecordsDialog(w, link, twin.cam.label, Path(self.dir))
        dlg.search()
        self.assertTrue(pump(lambda: f.query_channels))
        self.assertEqual(f.query_channels[0], 1)
        dlg.done(0)

    def test_old_cameras_json_loads(self):
        store = CameraStore(self.dir)
        store.dir.mkdir(parents=True, exist_ok=True)
        store.path.write_text('{"version": 1, "cameras": [{"name": "A", "host": "h", '
                              '"profile": "dvrip"}, {"name": "B", "host": "h", '
                              '"profile": "rtsp", "split": "top"}, {"name": "C", '
                              '"host": "h", "profile": "dvrip", "split": 3}]}',
                              encoding="utf-8")
        self.assertEqual([c.split for c in store.load()], ["", "", ""])


if __name__ == "__main__":
    unittest.main()
