"""Cadastro de câmera: tipo padrão e senha sem keyring instalado."""
import json
import os
import sys
import tempfile
import types
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402
from yoofree import vault  # noqa: E402
from yoofree.cameras import Camera, CameraStore  # noqa: E402
from yoofree.dvrip import DEFAULT_PORT as DVRIP_PORT, PROFILE_DVRIP  # noqa: E402
from yoofree.rtsp import PROFILE_RTSP, PROFILE_YOOSEE  # noqa: E402
from yoofree.ui import CameraDialog, MainWindow  # noqa: E402

app = QApplication.instance() or QApplication([])
_MISSING = object()


class NoKeyring(unittest.TestCase):
    """keyring ausente (import falha): nada toca o cofre real."""

    def setUp(self):
        self._saved = sys.modules.get("keyring", _MISSING)
        sys.modules["keyring"] = None  # import keyring -> ImportError
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        if self._saved is _MISSING:
            sys.modules.pop("keyring", None)
        else:
            sys.modules["keyring"] = self._saved
        self.tmp.cleanup()

    def test_vault_is_noop(self):
        self.assertFalse(vault.available())
        self.assertIsNone(vault.get("id"))
        self.assertFalse(vault.set("id", "segredo"))
        self.assertFalse(vault.delete("id"))

    def test_insecure_backend_refused(self):
        plain = type("PlaintextKeyring", (), {"__module__": "keyrings.alt.file"})
        sys.modules["keyring"] = types.SimpleNamespace(get_keyring=plain)
        self.assertFalse(vault.available())

    def test_dialog_warns_and_password_stays_in_memory(self):
        dlg = CameraDialog(None)
        self.assertFalse(dlg.remember_box.isEnabled())
        self.assertFalse(dlg.vault_note.isHidden())
        self.assertIn("indisponível", dlg.vault_note.text())
        dlg.host.setText("127.0.0.1")
        dlg.password.setText("S3nha-teste")
        dlg._save()
        self.assertEqual(dlg.result(), QDialog.Accepted)
        self.assertEqual(dlg.new_password, "S3nha-teste")
        self.assertFalse(dlg.remember)

        store = CameraStore(self.tmp.name)
        win = MainWindow(store=store)
        try:
            tile = win._add_tile(dlg.result_cam, "")
            win._apply_dialog(tile, dlg)
            self.assertEqual(tile.password, "S3nha-teste")
            text = open(store.path, encoding="utf-8").read()
            self.assertNotIn("S3nha-teste", text)
            self.assertEqual(json.loads(text)["cameras"][0]["host"], "127.0.0.1")
        finally:
            win.shutdown()
            win.deleteLater()


class DialogDefaults(unittest.TestCase):
    def setUp(self):
        self._saved = sys.modules.get("keyring", _MISSING)
        sys.modules["keyring"] = None

    def tearDown(self):
        if self._saved is _MISSING:
            sys.modules.pop("keyring", None)
        else:
            sys.modules["keyring"] = self._saved

    def test_new_camera_is_yoosee_554(self):
        dlg = CameraDialog(None)
        self.assertEqual(dlg._profile(), PROFILE_YOOSEE)
        self.assertEqual(dlg.port.value(), 554)
        dlg.profile.setCurrentIndex(dlg.profile.findData(PROFILE_DVRIP))
        self.assertEqual(dlg.port.value(), DVRIP_PORT)
        dlg.profile.setCurrentIndex(dlg.profile.findData(PROFILE_YOOSEE))
        self.assertEqual(dlg.port.value(), 554)
        dlg.host.setText("127.0.0.1")
        dlg._save()
        self.assertEqual((dlg.result_cam.profile, dlg.result_cam.port), (PROFILE_YOOSEE, 554))

    def test_scan_prefill_keeps_detected_type(self):
        found = Camera(name="x", host="127.0.0.1", port=DVRIP_PORT, profile=PROFILE_DVRIP)
        dlg = CameraDialog(None, prefill=found)
        self.assertEqual((dlg._profile(), dlg.port.value()), (PROFILE_DVRIP, DVRIP_PORT))

    def test_saved_camera_unchanged(self):
        for profile, port in ((PROFILE_DVRIP, DVRIP_PORT), (PROFILE_RTSP, 8554)):
            cam = Camera(name="x", host="127.0.0.1", port=port, profile=profile)
            dlg = CameraDialog(None, cam=cam)
            self.assertEqual((dlg._profile(), dlg.port.value()), (profile, port))

    def test_enter_saves_and_never_deletes(self):
        from PySide6.QtWidgets import QPushButton
        cam = Camera(name="x", host="127.0.0.1", port=DVRIP_PORT, profile=PROFILE_DVRIP)
        dlg = CameraDialog(None, cam=cam)
        buttons = {b.text(): b for b in dlg.findChildren(QPushButton)}
        self.assertFalse(buttons["Excluir"].autoDefault())
        self.assertFalse(buttons["Excluir"].isDefault())
        self.assertTrue(buttons["Salvar"].isDefault())


if __name__ == "__main__":
    unittest.main()
