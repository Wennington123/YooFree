"""Ordem das cameras: arrastar na lista lateral ou na grade, e persistir."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from yoofree import ui  # noqa: E402
from yoofree.cameras import Camera, CameraStore  # noqa: E402
from yoofree.dvrip import PROFILE_DVRIP  # noqa: E402

APP = QApplication.instance() or QApplication([])


class OrderTest(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("YOOFREE_CONFIG_DIR")
        os.environ["YOOFREE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="yoofree-ordem-")
        store = CameraStore()
        for port, name in enumerate("ABC", 9):  # portas diferentes: cameras diferentes
            # auth_failed: o quadro nao tenta conectar em lugar nenhum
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

    def names(self):
        return [t.cam.name for t in self.win.tiles]

    def saved(self):
        return [c.name for c in CameraStore().load()]

    def listed(self):
        tree = self.win.cam_list
        return [self.win._tile_by_id(tree.topLevelItem(i).data(0, Qt.UserRole)).cam.name
                for i in range(tree.topLevelItemCount())]

    def test_soltar_na_grade_assume_a_posicao_e_persiste(self):
        a, _, c = self.win.tiles
        self.win._move_tile(c.cam.id, a)
        self.assertEqual(self.names(), ["C", "A", "B"])
        self.assertEqual(self.saved(), ["C", "A", "B"])
        self.assertEqual(self.listed(), ["C", "A", "B"])
        self.win._move_tile(c.cam.id, self.win.tiles[2])  # para a frente tambem
        self.assertEqual(self.names(), ["A", "B", "C"])

    def test_soltar_sobre_si_mesmo_ou_id_desconhecido_nao_muda(self):
        a = self.win.tiles[0]
        self.win._move_tile(a.cam.id, a)
        self.win._move_tile("nao-existe", a)
        self.assertEqual(self.names(), ["A", "B", "C"])

    def test_reordenar_a_lista_lateral_reordena_a_grade(self):
        a, _, c = self.win.tiles
        self.win._list_drop(c.cam.id, a.cam.id, False)
        self.assertEqual(self.names(), ["C", "A", "B"])
        self.assertEqual(self.saved(), ["C", "A", "B"])
        self.assertEqual(self.listed(), ["C", "A", "B"])
        self.assertIs(self.win.grid.itemAtPosition(0, 0).widget(), c)
        self.win._list_clicked(self.win.cam_list.topLevelItem(1))
        self.assertIs(self.win.selected, a)

    def add_lenses(self):
        for name, channel in (("V", 0), ("V · lente 2", 1)):
            self.win._add_tile(Camera(name=name, host="10.255.0.1", profile=PROFILE_DVRIP,
                                      channel=channel, auth_failed=True), adhoc=True)
        self.win._refresh_sidebar()
        return self.win.tiles[-2:]

    def test_lentes_viram_um_grupo_na_lista(self):
        self.add_lenses()
        tree = self.win.cam_list
        self.assertEqual(tree.topLevelItemCount(), 4)
        head = tree.topLevelItem(3)
        self.assertEqual(head.childCount(), 2)
        self.assertTrue(head.text(0).startswith("V\n"))
        self.assertTrue(head.child(1).text(0).startswith("lente 2\n"))

    def test_arrastar_grupo_leva_as_lentes_juntas(self):
        v1, _ = self.add_lenses()
        head = "grupo:" + v1.cam.id
        self.win._list_drop(head, self.win.tiles[0].cam.id, False)
        self.assertEqual(self.names(), ["V", "V · lente 2", "A", "B", "C"])

    def test_arrastar_lente_so_troca_dentro_do_grupo(self):
        v1, v2 = self.add_lenses()
        self.win._list_drop(v2.cam.id, self.win.tiles[0].cam.id, False)  # fora: ignora
        self.assertEqual(self.names(), ["A", "B", "C", "V", "V · lente 2"])
        self.win._list_drop(v2.cam.id, v1.cam.id, False)
        self.assertEqual(self.names(), ["A", "B", "C", "V · lente 2", "V"])

    def test_layout_lista_e_grupo_recolhido_voltam_ao_reabrir(self):
        self.win._set_layout(9)
        self.win._toggle_sidebar()
        self.win.collapsed.add("xyz")
        self.win._save_view()
        self.win.shutdown()
        self.win = ui.MainWindow()
        self.assertEqual(self.win.layout_n, 9)
        self.assertFalse(self.win.sidebar_open)
        self.assertEqual(self.win.collapsed, {"xyz"})

    def test_camera_avulsa_nao_e_gravada_ao_reordenar(self):
        extra = self.win._add_tile(Camera(name="avulsa", host="127.0.0.1"), adhoc=True)
        self.win._move_tile(extra.cam.id, self.win.tiles[0])
        self.assertEqual(self.names(), ["avulsa", "A", "B", "C"])
        self.assertEqual(self.saved(), ["A", "B", "C"])


if __name__ == "__main__":
    unittest.main()
