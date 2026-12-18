"""CSD in-band: camera manda VPS/SPS/PPS em AUs proprios antes do IDR.

O DecodeWorker descarta AUs sem keyframe ate o primeiro IDR. Sem reanexar o
CSD capturado no keyframe o GStreamer/PyAV nunca recebe parametros e a tela
fica preta mesmo com o RTSP conectado (paridade com VideoDecoder.feed do
Android, que guarda o CSD do fluxo e configura o decoder com ele).
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from yoofree import ui  # noqa: E402
from yoofree.hevc import HevcDepacketizer  # noqa: E402
from yoofree.player import DecodeWorker  # noqa: E402

APP = QApplication.instance() or QApplication([])


def wait_until(cond, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def annexb_nals(data):
    out, starts = [], []
    i = 0
    while i + 3 <= len(data):
        if data[i:i + 4] == b"\x00\x00\x00\x01":
            starts.append((i, 4))
            i += 4
        else:
            i += 1
    for k, (pos, sc) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(data)
        out.append(data[pos + sc:end])
    return out


class FakePlayer(QObject):
    frameReady = Signal(object)
    error = Signal(str)

    def __init__(self):
        super().__init__()
        self.pushes = []

    def start(self, codec="hevc"):
        pass

    def stop(self):
        pass

    def push(self, annexb, pts_us):
        self.pushes.append((annexb, pts_us))


class FakeClient:
    def __init__(self, codec):
        self.codec = codec
        self.alive = True

    def stop(self):
        self.alive = False

    def is_keyframe(self, nals):
        if self.codec == "h264":
            return any(n and (n[0] & 0x1F) == 5 for n in nals)
        return HevcDepacketizer.is_keyframe(nals)


class InBandCsdTest(unittest.TestCase):
    def session(self, codec):
        player = FakePlayer()
        old = ui.create_player
        ui.create_player = lambda: player
        try:
            s = ui.CameraSession("cam")
        finally:
            ui.create_player = old
        s.client = FakeClient(codec)
        s.worker = DecodeWorker(player, "cam")
        s.worker.set_ready()
        self.addCleanup(s.stop)
        return s, player

    def check(self, codec, params, idr, param_types, idr_type):
        s, player = self.session(codec)
        # cameras reais mandam VPS/SPS/PPS em AUs separados (sem keyframe)
        for n in params:
            s._on_au(s._gen, [n], 0)
        self.assertTrue(wait_until(lambda: len(player.pushes) == 0, 0.2))
        self.assertEqual(s.worker.dropped, len(params))

        s._on_au(s._gen, [idr], 1000)
        self.assertTrue(wait_until(lambda: len(player.pushes) == 1))
        nals = annexb_nals(player.pushes[0][0])
        if codec == "h264":
            types = [n[0] & 0x1F for n in nals]
        else:
            types = [HevcDepacketizer.nal_type(n) for n in nals]
        self.assertEqual(types[:len(param_types)], list(param_types))
        self.assertEqual(types[-1], idr_type)

    def test_hevc_csd_antes_do_idr(self):
        self.check(
            "hevc",
            [b"\x40\x01\x0c\x01", b"\x42\x01\x01\x01", b"\x44\x01\xc0\x72"],
            b"\x26\x01\xae\x08",
            (32, 33, 34),
            19,
        )

    def test_h264_csd_antes_do_idr(self):
        self.check(
            "h264",
            [b"\x67\x42\x00\x1f\xaa", b"\x68\xce\x3c\x80"],
            b"\x65\x88\x84\x00",
            (7, 8),
            5,
        )


if __name__ == "__main__":
    unittest.main()
