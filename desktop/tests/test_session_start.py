"""CameraSession.start: cria o cliente RTSP e o ONVIF com os argumentos certos."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from yoofree import ui  # noqa: E402
from yoofree.rtsp import PROFILE_RTSP, PROFILE_YOOSEE  # noqa: E402

APP = QApplication.instance() or QApplication([])


class FakePlayer(QObject):
    frameReady = Signal(object)
    error = Signal(str)

    def start(self, codec="hevc"):
        pass

    def stop(self):
        pass

    def push(self, annexb, pts_us):
        pass


class FakeRtsp:
    calls = []

    def __init__(self, host, port=554, path="", password="", user="admin",
                 profile=PROFILE_YOOSEE, name="", **callbacks):
        self.host, self.port, self.path, self.user = host, port, path, user
        self.profile = profile
        self.started = False
        self.alive = True
        FakeRtsp.calls.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.alive = False


class FakeOnvif:
    calls = []

    def __init__(self, host, username="admin", password="", port=5000):
        self.host, self.username, self.password = host, username, password
        self.probed = False
        FakeOnvif.calls.append(self)

    def probe(self):
        self.probed = True

    def shutdown(self):
        pass


class SessionStartTest(unittest.TestCase):
    def setUp(self):
        FakeRtsp.calls = []
        FakeOnvif.calls = []
        self.patches = [
            mock.patch.object(ui, "create_player", return_value=FakePlayer()),
            mock.patch.object(ui, "RtspClient", FakeRtsp),
            mock.patch.object(ui, "OnvifPtz", FakeOnvif),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def test_yoosee_cria_onvif_com_username(self):
        s = ui.CameraSession("cam")
        self.addCleanup(s.stop)
        s.start("192.168.1.2", 554, "", "admin", "segredo", PROFILE_YOOSEE)
        self.assertEqual(len(FakeOnvif.calls), 1)
        onvif = FakeOnvif.calls[0]
        self.assertEqual((onvif.host, onvif.username, onvif.password),
                         ("192.168.1.2", "admin", "segredo"))
        self.assertTrue(onvif.probed)
        self.assertTrue(FakeRtsp.calls[0].started)

    def test_rtsp_padrao_nao_cria_onvif(self):
        s = ui.CameraSession("cam")
        self.addCleanup(s.stop)
        s.start("192.168.1.10", 554, "live/ch0", "admin", "", PROFILE_RTSP)
        self.assertEqual(FakeOnvif.calls, [])
        self.assertEqual(FakeRtsp.calls[0].profile, PROFILE_RTSP)


if __name__ == "__main__":
    unittest.main()
