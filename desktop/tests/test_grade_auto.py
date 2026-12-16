"""Grade automatica: linhas e colunas pelo tamanho da area; paginas so abaixo do piso."""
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

APP = QApplication.instance() or QApplication([])


class AutoShape(unittest.TestCase):
    def test_uma_camera_ocupa_tudo(self):
        self.assertEqual(ui.auto_shape(1, 1600, 900), (1, 1, 1))

    def test_dez_cameras_em_janela_larga_cabem_em_uma_pagina(self):
        self.assertEqual(ui.auto_shape(10, 1600, 900), (4, 3, 10))

    def test_janela_alta_prefere_menos_colunas(self):
        cols, rows, per = ui.auto_shape(4, 500, 1200)
        self.assertEqual((cols, rows, per), (1, 4, 4))

    def test_abaixo_do_piso_divide_em_paginas(self):
        cols, rows, per = ui.auto_shape(20, 800, 600)
        self.assertEqual((cols, rows, per), (2, 3, 6))

    def test_area_minuscula_mostra_uma_por_pagina(self):
        self.assertEqual(ui.auto_shape(5, 100, 100), (1, 1, 1))

    def test_sem_cameras_nao_quebra(self):
        self.assertEqual(ui.auto_shape(0, 800, 600), (1, 1, 1))


class AutoWindow(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("YOOFREE_CONFIG_DIR")
        os.environ["YOOFREE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="yoofree-auto-")
        store = CameraStore()
        for port, name in enumerate("ABCDEF", 9):
            store.upsert(Camera(name=name, host="127.0.0.1", port=port, profile=PROFILE_DVRIP,
                                auth_failed=True))
        self.win = ui.MainWindow()

    def tearDown(self):
        self.win.shutdown()
        self.win.deleteLater()
        if self._old is None:
            os.environ.pop("YOOFREE_CONFIG_DIR", None)
        else:
            os.environ["YOOFREE_CONFIG_DIR"] = self._old

    def area(self, w, h):
        return mock.patch.object(self.win, "_auto_area", return_value=(w, h))

    def test_padrao_sem_preferencia_e_automatico_sem_vagas_vazias(self):
        self.assertEqual(self.win.layout_n, 0)
        with self.area(1600, 900):
            self.win._relayout()
            self.assertEqual(self.win.slots, [])
            self.assertEqual(len(self.win._visible_tiles()), 6)
            self.assertFalse(self.win.pager.isVisibleTo(self.win))

    def test_area_pequena_pagina_e_volta_ao_crescer(self):
        with self.area(700, 400):
            self.win._relayout()
            self.assertLess(len(self.win._visible_tiles()), 6)
            self.assertGreater(self.win._page_count(), 1)
        with self.area(1920, 1080):
            self.win._auto_refresh()
            self.assertEqual(len(self.win._visible_tiles()), 6)
            self.assertEqual(self.win._page_count(), 1)

    def test_refresh_sem_mudanca_de_forma_nao_refaz_a_grade(self):
        with self.area(1600, 900):
            self.win._relayout()
            with mock.patch.object(self.win, "_relayout") as relayout:
                self.win._auto_refresh()
                relayout.assert_not_called()

    def test_escolha_manual_continua_e_persiste(self):
        self.win._set_layout(4)
        self.assertEqual(self.win._per_page(), 4)
        self.assertEqual(ui.load_view(self.win.store.dir)["layout"], 4)
        self.win._set_layout(0)
        self.assertEqual(ui.load_view(self.win.store.dir)["layout"], 0)
        self.assertTrue(self.win.layout_buttons[0].isChecked())

    def test_tela_cheia_de_uma_camera_nao_herda_colunas(self):
        tile = self.win.tiles[2]
        with self.area(1600, 900):
            self.win._expand(tile)
        self.assertIs(self.win.grid.itemAtPosition(0, 0).widget(), tile)
        self.assertIsNone(self.win.grid.itemAtPosition(0, 1))


if __name__ == "__main__":
    unittest.main()
