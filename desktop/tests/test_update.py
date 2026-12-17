"""Aviso de versao: comparacao, filtro desktop-*, falha de rede muda, intervalo de 24 h."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from yoofree import __version__, ui, update  # noqa: E402
from yoofree.cameras import Camera, CameraStore, load_view, save_view  # noqa: E402
from yoofree.dvrip import PROFILE_DVRIP  # noqa: E402

APP = QApplication.instance() or QApplication([])
URL = "https://github.com/Wennington123/YooFree/releases/tag/desktop-v9.0.0"


def rel(tag, **kw):
    return {"tag_name": tag, "html_url": URL, **kw}


class Pure(unittest.TestCase):
    def test_versao_comparada_como_numero(self):
        self.assertTrue(update.is_newer("0.10.0", "0.9.0"))
        self.assertFalse(update.is_newer("0.3.0", "0.3.0"))
        self.assertFalse(update.is_newer("0.2.9", "0.3.0"))
        self.assertFalse(update.is_newer("abc", "0.3.0"))
        self.assertFalse(update.is_newer(None, "0.3.0"))

    def test_ignora_android_rascunho_e_prerelease(self):
        releases = [rel("v1.0.20"), rel("desktop-v0.4.0", draft=True),
                    rel("desktop-v0.5.0", prerelease=True), rel("desktop-v0.3.0"),
                    rel("desktop-v0.3.10"), rel("desktop-v0.3.9")]
        self.assertEqual(update.latest_desktop(releases), ("0.3.10", URL))

    def test_ignora_url_fora_do_repositorio_e_tag_invalida(self):
        bad = [rel("desktop-v9.9.9", html_url="https://evil.example/x"),
               rel("desktop-vx.y"), {"tag_name": 5}, "lixo", None]
        self.assertIsNone(update.latest_desktop(bad))
        self.assertIsNone(update.latest_desktop({"message": "rate limit"}))

    def test_fetch_falha_em_silencio(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError("sem rede")):
            self.assertIsNone(update.fetch_latest())
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = b"nao e json"
        with mock.patch("urllib.request.urlopen", return_value=resp):
            self.assertIsNone(update.fetch_latest())
        resp.__enter__.return_value.read.return_value = b"x" * ((1 << 20) + 1)
        with mock.patch("urllib.request.urlopen", return_value=resp):
            self.assertIsNone(update.fetch_latest())

    def test_intervalo_de_24h(self):
        self.assertTrue(update.is_due(None, 1000))
        self.assertTrue(update.is_due("x", 1000))
        self.assertFalse(update.is_due(1000, 1000 + 3600))
        self.assertTrue(update.is_due(1000, 1000 + 86400))
        self.assertTrue(update.is_due(5000, 1000))  # relogio voltou


class Window(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("YOOFREE_CONFIG_DIR")
        os.environ["YOOFREE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="yoofree-upd-")
        store = CameraStore()
        store.upsert(Camera(name="A", host="127.0.0.1", port=9, profile=PROFILE_DVRIP,
                            auth_failed=True))
        self.win = ui.MainWindow()

    def tearDown(self):
        self.win.shutdown()
        self.win.deleteLater()
        if self._old is None:
            os.environ.pop("YOOFREE_CONFIG_DIR", None)
        else:
            os.environ["YOOFREE_CONFIG_DIR"] = self._old

    def test_rodape_mostra_versao_instalada(self):
        self.assertEqual(self.win.version_btn.text(), f"YooFree {__version__}")
        self.assertFalse(self.win.version_btn.property("update"))

    def test_versao_nova_vira_aviso_e_persiste(self):
        self.win._on_update_done(("99.0.0", URL), False)
        self.assertIn("99.0.0", self.win.version_btn.text())
        self.assertTrue(self.win.version_btn.property("update"))
        saved = load_view(self.win.store.dir)
        self.assertEqual(saved["update_latest"]["version"], "99.0.0")
        self.assertIsInstance(saved["last_update_check"], float)

    def test_aviso_salvo_reaparece_sem_rede_e_some_se_ja_atualizou(self):
        save_view(self.win.store.dir, {"update_latest": {"version": "99.0.0", "url": URL}})
        self.assertEqual(self.win._stored_update(load_view(self.win.store.dir)), ("99.0.0", URL))
        save_view(self.win.store.dir, {"update_latest": {"version": "0.0.1", "url": URL}})
        self.assertIsNone(self.win._stored_update(load_view(self.win.store.dir)))
        save_view(self.win.store.dir, {"update_latest": {"version": "99.0.0", "url": "http://x"}})
        self.assertIsNone(self.win._stored_update(load_view(self.win.store.dir)))

    def test_falha_automatica_e_silenciosa_e_manual_avisa(self):
        self.win._on_update_done(None, False)
        self.assertEqual(self.win.version_btn.text(), f"YooFree {__version__}")
        self.win._on_update_done(None, True)
        self.assertIn("Sem conexão", self.win.version_btn.text())

    def test_manual_sem_novidade_diz_que_esta_atualizado(self):
        self.win._on_update_done((__version__, URL), True)
        self.assertIn("mais recente", self.win.version_btn.text())

    def test_desligado_ou_recente_nao_consulta(self):
        with mock.patch.object(ui.threading, "Thread") as thread:
            self.win._set_check_updates(False)
            self.win.start_update_check()
            thread.assert_not_called()
            self.win._set_check_updates(True)
            save_view(self.win.store.dir, {"last_update_check": ui.time.time()})
            self.win.start_update_check()
            thread.assert_not_called()
            self.win.start_update_check(manual=True)  # manual ignora o intervalo
            thread.assert_called_once()

    def test_salvar_a_tela_nao_apaga_as_chaves_de_atualizacao(self):
        self.win._on_update_done(("99.0.0", URL), False)
        self.win._set_check_updates(False)
        self.win._toggle_sidebar()
        saved = load_view(self.win.store.dir)
        self.assertEqual(saved["update_latest"]["version"], "99.0.0")
        self.assertIs(saved["check_updates"], False)

    def test_barra_recolhida_so_mostra_seta_quando_ha_versao(self):
        self.win._toggle_sidebar()
        self.assertFalse(self.win.version_btn.isVisibleTo(self.win))
        self.win._on_update_done(("99.0.0", URL), False)
        self.assertEqual(self.win.version_btn.text(), "↑")
        self.assertTrue(self.win.version_btn.isVisibleTo(self.win))

    def test_clique_sem_versao_nova_verifica_uma_vez_e_avisa(self):
        with mock.patch.object(ui.threading, "Thread") as thread:
            self.win._version_clicked()
            self.win._version_clicked()  # consulta em andamento: nao empilha
            thread.assert_called_once()
        self.assertIn("Verificando", self.win.version_btn.text())
        self.win._on_update_done((__version__, URL), True)
        self.assertIn("mais recente", self.win.version_btn.text())

    def test_clique_abre_a_pagina_so_quando_ha_versao(self):
        with mock.patch.object(ui.QDesktopServices, "openUrl") as open_url, \
                mock.patch.object(ui.threading, "Thread"):
            self.win._version_clicked()
            open_url.assert_not_called()
            self.win._on_update_done(("99.0.0", URL), False)
            self.win._version_clicked()
            open_url.assert_called_once()


if __name__ == "__main__":
    unittest.main()
