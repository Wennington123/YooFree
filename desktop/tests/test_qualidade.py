"""Qualidade na grade: principal quando o quadro e maior que o stream leve."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from yoofree import ui  # noqa: E402
from yoofree.cameras import Camera, CameraStore  # noqa: E402
from yoofree.dvrip import PROFILE_DVRIP  # noqa: E402
from yoofree.dvrip_live import EXTRA, MAIN  # noqa: E402

APP = QApplication.instance() or QApplication([])


class QualityTest(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("YOOFREE_CONFIG_DIR")
        os.environ["YOOFREE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="yoofree-qual-")
        store = CameraStore()
        for port, name in enumerate("AB", 9):
            store.upsert(Camera(name=name, host="127.0.0.1", port=port, profile=PROFILE_DVRIP,
                                auth_failed=True))
        self.win = ui.MainWindow()
        self.tile = self.win.tiles[0]

    def tearDown(self):
        self.win.shutdown()
        self.win.deleteLater()
        if self._old is None:
            os.environ.pop("YOOFREE_CONFIG_DIR", None)
        else:
            os.environ["YOOFREE_CONFIG_DIR"] = self._old

    def wanted(self, phys_width, current=None):
        self.tile.raw_path = current
        with mock.patch.object(self.tile.video, "width", return_value=int(phys_width)), \
                mock.patch.object(self.tile.video, "devicePixelRatioF", return_value=1.0):
            return self.win._wanted_path(self.tile)

    def test_sem_medida_do_leve_fica_no_leve(self):
        self.assertEqual(self.wanted(1600), EXTRA)

    def test_quadro_maior_que_o_leve_usa_o_principal(self):
        self.tile.sizes[EXTRA] = (640, 360)
        self.assertEqual(self.wanted(1000), MAIN)
        self.assertEqual(self.wanted(545), MAIN)
        self.assertEqual(self.wanted(300), EXTRA)

    def test_faixa_intermediaria_mantem_o_atual(self):
        self.tile.sizes[EXTRA] = (640, 360)
        self.assertEqual(self.wanted(430, current=MAIN), MAIN)
        self.assertEqual(self.wanted(430, current=EXTRA), EXTRA)

    def test_desligado_na_camera_sempre_principal(self):
        self.tile.cam.substream = False
        self.tile.sizes[EXTRA] = (640, 360)
        self.assertEqual(self.wanted(100), MAIN)

    def test_modo_fluidez_sempre_leve_na_grade(self):
        self.tile.sizes[EXTRA] = (640, 360)
        self.win.quality = "perf"
        self.assertEqual(self.wanted(2000), EXTRA)

    def test_modo_qualidade_sempre_principal(self):
        self.win.quality = "quality"
        self.assertEqual(self.wanted(50), MAIN)

    def test_seletor_persiste_e_reavalia(self):
        self.win.quality_box.setCurrentIndex(self.win.quality_box.findData("quality"))
        self.assertEqual(self.win.quality, "quality")
        self.assertEqual(ui.load_view(self.win.store.dir)["quality"], "quality")
        self.win.shutdown()
        self.win = ui.MainWindow()
        self.assertEqual(self.win.quality_box.currentData(), "quality")

    def test_modo_invalido_no_arquivo_vira_automatico(self):
        ui.save_view(self.win.store.dir, {"quality": "xyz"})
        win = ui.MainWindow()
        self.assertEqual(win.quality, "auto")
        win.shutdown()
        win.deleteLater()

    def test_tela_cheia_usa_o_principal(self):
        self.tile.sizes[EXTRA] = (640, 360)
        self.win.expanded = self.tile
        self.assertEqual(self.wanted(100), MAIN)
        self.win.expanded = None


if __name__ == "__main__":
    unittest.main()
