"""Audio ao vivo: quadro 0xFA, A-law, saida (com dublê) e qual camera toca."""
import os
import struct
import sys
import tempfile
import types
import unittest
import warnings
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from fake_dvrip import Fake, h264_stream  # noqa: E402
from test_dvrip_live import H264, PW, wait_until  # noqa: E402
from yoofree import audio, ui  # noqa: E402
from yoofree.cameras import Camera, CameraStore  # noqa: E402
from yoofree.dvrip import PROFILE_DVRIP  # noqa: E402
from yoofree.dvrip_live import DvripLiveClient  # noqa: E402
from yoofree.dvrip_records import G711A, AudioFrame, FrameParser, VideoFrame  # noqa: E402
from yoofree.rtsp import LIVE, PROFILE_RTSP, RECONNECTING  # noqa: E402

APP = QApplication.instance() or QApplication([])
# inicio de um quadro capturado de camera real; o resto do payload e silencio
REAL_HEAD = bytes.fromhex("000001fa0e024001d454d4d55555d4d7d6d45455")
REAL_FRAME = REAL_HEAD + b"\xd5" * (8 + 320 - len(REAL_HEAD))


def audio_frame(payload, codec=0x0E, rate=2):
    return b"\x00\x00\x01\xfa" + bytes([codec, rate]) + struct.pack("<H", len(payload)) + payload


class ParserTest(unittest.TestCase):
    def test_quadro_real_partido_em_pedacos(self):
        p = FrameParser(audio=True)
        out = []
        data = REAL_FRAME * 3
        for i in range(0, len(data), 7):
            out += p.feed(data[i:i + 7])
        self.assertEqual(len(out), 3)
        for frame in out:
            self.assertIsInstance(frame, AudioFrame)
            self.assertEqual((frame.codec, frame.sample_rate_hz), (G711A, 8000))
            self.assertEqual(frame.payload, REAL_FRAME[8:])

    def test_codec_desconhecido_e_ignorado_sem_perder_o_seguinte(self):
        out = FrameParser(audio=True).feed(audio_frame(b"\x01" * 40, codec=0x0A) + REAL_FRAME)
        self.assertEqual([f.payload for f in out], [REAL_FRAME[8:]])

    def test_taxa_desconhecida_vira_8000(self):
        frame, = FrameParser(audio=True).feed(audio_frame(b"\xd5" * 10, rate=0x7F))
        self.assertEqual(frame.sample_rate_hz, 8000)

    def test_payload_vazio_ou_com_start_code(self):
        tricky = b"\x00\x00\x01\xfc" * 5
        out = FrameParser(audio=True).feed(audio_frame(b"") + audio_frame(tricky))
        self.assertEqual([f.payload for f in out], [tricky])

    def test_audio_e_opcional_e_nao_muda_o_video(self):
        stream, aus = h264_stream(6)
        self.assertEqual([f.nals for f in FrameParser().feed(stream)], aus)
        mixed = FrameParser(audio=True).feed(stream)
        self.assertEqual([f.nals for f in mixed if isinstance(f, VideoFrame)], aus)
        self.assertIsInstance(mixed[4], AudioFrame)


class AlawTest(unittest.TestCase):
    def test_valores_conhecidos(self):
        pcm = audio.alaw_to_pcm16(b"\xd5\x55\xaa\x2a\x80\x00")
        self.assertEqual(struct.unpack("=6h", pcm), (8, -8, 32256, -32256, 5504, -5504))

    def test_tabela_inteira_igual_ao_audioop(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                import audioop
            except ImportError:
                self.skipTest("audioop saiu do Python 3.13")
        data = bytes(range(256))
        self.assertEqual(audio.alaw_to_pcm16(data), audioop.alaw2lin(data, 2))


class LiveClientTest(unittest.TestCase):
    def run_live(self, frames, **fake):
        f = Fake(password=PW, live_frames=frames, **fake)
        events, states = [], []
        c = DvripLiveClient("127.0.0.1", port=f.port, password=PW, name="t",
                            on_state=lambda kind, _msg: states.append(kind),
                            on_access_unit=lambda nals, pts: events.append("v"),
                            on_audio_frame=lambda data, rate: events.append((data, rate)))
        c.start()

        def close():
            c.stop()
            c.join(5)
            f.close()
        self.addCleanup(close)
        return events, states

    def test_audio_so_depois_do_video_ao_vivo(self):
        events, _ = self.run_live([REAL_FRAME, REAL_FRAME] + H264[:10] + [REAL_FRAME])
        self.assertTrue(wait_until(lambda: any(e != "v" for e in events)))
        self.assertEqual(events[:10], ["v"] * 10)
        self.assertEqual(events[10], (REAL_FRAME[8:], 8000))

    def test_so_audio_ainda_conta_como_video_parado(self):
        events, states = self.run_live(H264[:1] + [REAL_FRAME] * 2000, live_fps=50)
        self.assertTrue(wait_until(lambda: RECONNECTING in states))
        self.assertIn(LIVE, states)
        self.assertGreater(len(events), 5)


class FakeSink:
    def __init__(self, rate):
        self.rate = rate
        self.size = audio._bytes_for(audio.BUFFER_MS, rate)
        self.written = b""
        self.stopped = False
        self.error_name, self.state_name = "NoError", "ActiveState"

    def bufferSize(self):  # noqa: N802
        return self.size

    def bytesFree(self):  # noqa: N802
        return self.size - len(self.written)

    def write(self, data):
        self.written += data

    def error(self):
        return types.SimpleNamespace(name=self.error_name)

    def state(self):
        return types.SimpleNamespace(name=self.state_name)

    def stop(self):
        self.stopped = True

    def deleteLater(self):  # noqa: N802
        pass


class PlayerTest(unittest.TestCase):
    PACKET = b"\x01\x02" * 320  # 40 ms a 8 kHz

    def setUp(self):
        self.sinks = []

        def open_sink(rate):
            sink = FakeSink(rate)
            self.sinks.append(sink)
            return sink, sink
        self.open = mock.patch.object(audio, "open_sink", side_effect=open_sink).start()
        mock.patch.object(audio.AudioPlayer, "_watch_devices").start()
        self.addCleanup(mock.patch.stopall)
        self.player = audio.AudioPlayer()

    def test_junta_antes_de_tocar_e_depois_escreve_direto(self):
        self.player.feed(self.PACKET, 8000)
        self.player.feed(self.PACKET, 8000)
        self.assertEqual(self.sinks[0].written, b"")
        self.player.feed(self.PACKET, 8000)
        self.assertEqual(self.sinks[0].written, self.PACKET * 3)
        self.player.feed(self.PACKET, 8000)
        self.assertEqual(self.sinks[0].written, self.PACKET * 4)

    def test_troca_de_taxa_recria_a_saida(self):
        for rate in (8000, 8000, 16000):
            self.player.feed(self.PACKET, rate)
        self.assertEqual([s.rate for s in self.sinks], [8000, 16000])
        self.assertTrue(self.sinks[0].stopped)

    def test_rajada_nao_acumula_atraso(self):
        for _ in range(200):
            self.player.feed(self.PACKET, 8000)
        sink = self.sinks[0]
        self.assertEqual(len(sink.written), sink.size)
        self.assertLessEqual(len(self.player._pending), audio._bytes_for(audio.PREBUFFER_MS, 8000))

    def test_saida_com_erro_e_reaberta(self):
        self.player.feed(self.PACKET, 8000)
        self.sinks[0].error_name = "IOError"
        self.player.feed(self.PACKET, 8000)
        self.assertEqual(len(self.sinks), 2)
        self.assertTrue(self.sinks[0].stopped)

    def test_sem_saida_nao_lanca_nem_tenta_a_cada_pacote(self):
        for failure in (None, ImportError("libpulse.so.0"), OSError("x")):
            player = audio.AudioPlayer()
            self.open.reset_mock()
            self.open.side_effect = [failure] if failure else (lambda rate: None)
            for _ in range(20):
                player.feed(self.PACKET, 8000)
            self.assertEqual(self.open.call_count, 1)
            player.stop()

    def test_nova_saida_de_audio_libera_a_tentativa(self):
        self.open.side_effect = lambda rate: None
        self.player.feed(self.PACKET, 8000)
        self.player._on_outputs_changed()
        self.player.feed(self.PACKET, 8000)
        self.assertEqual(self.open.call_count, 2)


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.s = ui.CameraSession("cam")
        self.s.audio = mock.Mock()

    def test_mudo_ou_cliente_antigo_nao_toca(self):
        self.s._on_audio(self.s._gen, b"\xd5", 8000)
        self.s.set_audible(True)
        self.s._on_audio(self.s._gen - 1, b"\xd5", 8000)
        APP.processEvents()
        self.s.audio.feed.assert_not_called()

    def test_toca_decodificado(self):
        self.s.set_audible(True)
        self.s._on_audio(self.s._gen, b"\xd5", 8000)
        self.s.audio.feed.assert_not_called()  # so na volta ao laco da UI
        APP.processEvents()
        self.s.audio.feed.assert_called_once_with(struct.pack("=h", 8), 8000)

    def test_pacote_na_fila_nao_reabre_depois_do_stop(self):
        self.s.set_audible(True)
        self.s._on_audio(self.s._gen, b"\xd5", 8000)
        self.s.stop()
        APP.processEvents()
        self.s.audio.feed.assert_not_called()
        self.assertTrue(self.s.audible)  # reconectar volta a tocar


class WindowTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ,
                              {"YOOFREE_CONFIG_DIR": tempfile.mkdtemp(prefix="yoofree-audio-")})
        env.start()
        self.addCleanup(env.stop)
        store = CameraStore()
        for port, name in enumerate("ABC", 9):
            store.upsert(Camera(name=name, host="127.0.0.1", port=port, profile=PROFILE_DVRIP,
                                auth_failed=True))
        store.upsert(Camera(name="R", host="127.0.0.1", port=12, profile=PROFILE_RTSP,
                            auth_failed=True))
        self.win = ui.MainWindow()
        self.a, self.b, self.c, self.rtsp = self.win.tiles
        self.win._set_layout(4)

        def close():
            self.win.shutdown()
            self.win.deleteLater()
        self.addCleanup(close)

    def playing(self):
        return [t.cam.name for t in self.win.tiles if t.session.audible]

    def test_grade_nao_toca_nada_sem_pedido(self):
        self.assertEqual(self.playing(), [])
        self.win._expand(self.b)
        self.assertEqual(self.playing(), [])
        self.win._expand(None)
        self.assertEqual(self.playing(), [])

    def test_botao_liga_e_desliga_a_selecionada(self):
        for tile, expected in ((self.a, ["A"]), (self.b, ["B"]), (self.b, [])):
            self.win._select(tile)
            self.win._toggle_sound()
            self.assertEqual(self.playing(), expected)

    def test_ligar_outra_cala_a_anterior(self):
        self.win._select(self.a)
        self.win._toggle_sound()
        self.win._select(self.b)
        self.win._toggle_sound()
        self.assertEqual(self.playing(), ["B"])

    def test_ampliar_outra_cala_a_ligada_e_volta_ao_fechar(self):
        self.win._select(self.b)
        self.win._toggle_sound()
        self.win._expand(self.c)
        self.assertEqual(self.playing(), [])
        self.win._expand(None)
        self.assertEqual(self.playing(), ["B"])

    def test_botao_so_no_tipo_dvrip(self):
        self.win._select(self.rtsp)
        self.assertFalse(self.win.btn_sound.isVisibleTo(self.win))
        self.win._toggle_sound()
        self.assertEqual(self.playing(), [])
        self.win._select(self.a)
        self.assertTrue(self.win.btn_sound.isVisibleTo(self.win))

    def test_botao_acompanha_estado_ligado_por_ampliar_e_layout(self):
        self.win._select(self.a)
        for change, tip in ((lambda: self.win._expand(self.a), "Ouvir (M)"),
                            (self.win._toggle_sound, "Silenciar (M)"),
                            (lambda: self.win._expand(None), "Silenciar (M)"),
                            (self.win._toggle_sound, "Ouvir (M)"),
                            (lambda: self.win._set_layout(1), "Ouvir (M)")):
            change()
            self.assertEqual(self.win.btn_sound.toolTip(), tip)

    def test_excluir_a_que_toca(self):
        self.win._select(self.a)
        self.win._toggle_sound()
        self.win._delete(self.a)
        self.assertIsNone(self.win.listening)
        self.assertEqual(self.playing(), [])


if __name__ == "__main__":
    unittest.main()
