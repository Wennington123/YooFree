"""Interface do YooFree desktop (PySide6)."""

import datetime as dt
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QImage, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .hevc import HevcDepacketizer
from .muxer import Mp4Muxer
from .player import create_player
from .rtsp import RtspClient

MIN_ZOOM, MAX_ZOOM, ZOOM_STEP = 1.0, 5.0, 0.5
MAX_DECODE_LAG = 0.5  # s; acima disso pula ate o proximo keyframe


def default_output_dir() -> Path:
    """Pasta de gravacao, respeitando a convencao de cada sistema."""
    if sys.platform == "darwin":
        base = Path.home() / "Movies"        # ~/Movies/YooFree no macOS
    else:
        videos = Path.home() / "Videos"      # Linux/Windows
        base = videos if videos.is_dir() else Path.home()
    return base / "YooFree"


class VideoWidget(QWidget):
    """Mostra o frame com fit + zoom + rotacao."""

    def __init__(self):
        super().__init__()
        self._image = None
        self.zoom = 1.0
        self.rotation = 0
        self.setMinimumSize(480, 270)
        self.setStyleSheet("background:#000;")

    def set_image(self, img):
        self._image = img
        self.update()

    def clear(self):
        self._image = None
        self.update()

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.black)
        if self._image is None:
            return
        iw, ih = self._image.width(), self._image.height()
        rot = self.rotation % 360
        rw, rh = (ih, iw) if rot in (90, 270) else (iw, ih)
        w, h = max(self.width(), 1), max(self.height(), 1)
        fit = min(w / rw, h / rh) * self.zoom
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.translate(w / 2, h / 2)
        painter.rotate(rot)
        painter.scale(fit, fit)
        painter.drawImage(QPointF(-iw / 2, -ih / 2), self._image)


class Controller(QObject):
    """Ponte entre as threads do RTSP e a UI (sinais enfileirados)."""

    clientClosed = Signal(object)
    stateChanged = Signal(str)
    auReceived = Signal(list, int, float)

    def __init__(self):
        super().__init__()
        self.player = create_player()
        self.client = None
        self.muxer = None
        self.vps = self.sps = self.pps = None
        self.recording = False
        self.skip_to_key = False

    def start(self, host, password=""):
        self.vps = self.sps = self.pps = None
        self.skip_to_key = False
        self.player.start()
        self.client = RtspClient(
            host,
            on_access_unit=lambda nals, pts: self.auReceived.emit(nals, pts, time.monotonic()),
            on_state=lambda msg: self.stateChanged.emit(msg),
            password=password,
            on_closed=lambda: self.clientClosed.emit(client),
        )
        client = self.client
        self.client.start()

    def stop(self):
        self.stop_recording()
        if self.client:
            self.client.stop()
        self.player.stop()
        self.client = None

    def stop_recording(self):
        if self.muxer:
            self.muxer.close()
            self.muxer = None
        self.recording = False

    def ptz(self, cmd):
        if self.client:
            self.client.send_ptz(cmd)

    def capture_csd(self, nals):
        if self.vps and self.sps and self.pps:
            return
        for n in nals:
            if len(n) < 2:
                continue
            t = HevcDepacketizer.nal_type(n)
            if t == 32 and not self.vps:
                self.vps = n
            elif t == 33 and not self.sps:
                self.sps = n
            elif t == 34 and not self.pps:
                self.pps = n

    def toggle_recording(self, out_dir: Path):
        if self.recording:
            self.muxer.close()
            name = Path(self.muxer.path).name
            count = self.muxer.sample_count
            self.muxer = None
            self.recording = False
            return f"Gravacao salva: {name} ({count} quadros)"
        if not (self.vps and self.sps and self.pps):
            return "Aguarde o video iniciar para gravar"
        out_dir.mkdir(parents=True, exist_ok=True)
        name = "YooFree_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S") + ".mp4"
        self.muxer = Mp4Muxer(out_dir / name, self.vps, self.sps, self.pps)
        self.recording = True
        return f"Gravando: {name}"


class MainWindow(QWidget):
    def __init__(self, host=None, password=""):
        super().__init__()
        self.setWindowTitle("YooFree")
        self.resize(960, 720)
        self.setStyleSheet(
            "QWidget{background:#0E1116;color:#E7EAF0;font-size:13px;}"
            "QLineEdit{background:#161C24;border:1px solid #2A3543;border-radius:6px;padding:6px;}"
            "QPushButton{background:#7C6CF0;color:#0B0F14;border:0;border-radius:6px;padding:8px 12px;font-weight:600;}"
            "QPushButton:disabled{background:#2A3543;color:#6B7686;}"
            "QPushButton#ptz{background:#232C38;color:#E7EAF0;}"
            "QLabel#status{color:#9BB0C4;}"
        )
        self.controller = Controller()
        self.controller.stateChanged.connect(self._on_state)
        self.controller.clientClosed.connect(self._on_client_closed)
        self.controller.auReceived.connect(self._on_au)
        self.controller.player.frameReady.connect(self._on_frame)
        self.controller.player.error.connect(self._on_state)
        self.out_dir = default_output_dir()

        self.video = VideoWidget()
        self.status = QLabel("Parado")
        self.status.setObjectName("status")
        self.ip = QLineEdit("")
        self.ip.setPlaceholderText("IP da camera (ex.: 192.168.1.2)")
        self.password = QLineEdit(password)
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("senha (opcional)")
        self.password.setMaximumWidth(160)

        self.btn_conn = QPushButton("Conectar")
        self.btn_conn.clicked.connect(self._toggle_conn)
        self.btn_rec = QPushButton("Gravar")
        self.btn_rec.setEnabled(False)
        self.btn_rec.clicked.connect(self._toggle_rec)
        self.btn_rotate = QPushButton("Girar")
        self.btn_rotate.clicked.connect(self._rotate)
        self.btn_zoom_out = QPushButton("−")
        self.btn_zoom_in = QPushButton("+")
        # Toque rapido = zoom digital da tela (como antes); segurar = zoom da
        # CAMERA (ZOOM_OUT/ZOOM_IN repetidos, ZOOM_STOP ao soltar) — issue #29.
        for btn, zoom_in in ((self.btn_zoom_in, True), (self.btn_zoom_out, False)):
            btn.pressed.connect(lambda z=zoom_in: self._zoom_press(z))
            btn.released.connect(lambda z=zoom_in: self._zoom_release(z))
        self.zoom_label = QLabel("1.0x")

        top = QHBoxLayout()
        top.addWidget(QLabel("IP:"))
        top.addWidget(self.ip, 1)
        top.addWidget(self.password)
        top.addWidget(self.btn_conn)
        top.addWidget(self.btn_rec)
        top.addWidget(self.btn_rotate)
        top.addWidget(self.btn_zoom_out)
        top.addWidget(self.zoom_label)
        top.addWidget(self.btn_zoom_in)

        ptz = QHBoxLayout()
        self.ptz_buttons = {}
        for label, cmd in (("^", "UP"), ("v", "DOWN"), ("<", "LEFT"), (">", "RIGHT")):
            b = QPushButton(label)
            b.setObjectName("ptz")
            b.setFixedWidth(48)
            b.setEnabled(False)
            # Ciclo de pressionar/soltar (issue #29): o comando sai no pressed
            # e repete no autoRepeat enquanto o botao fica segurado; o
            # released manda o STOP. Antes so saia no clicked (ACTION_UP).
            b.setAutoRepeat(True)
            b.setAutoRepeatDelay(400)
            b.setAutoRepeatInterval(400)
            b.pressed.connect(lambda c=cmd: self.controller.ptz(c))
            b.clicked.connect(lambda _=False, c=cmd: self._ptz_repeat(c))
            b.released.connect(lambda: self.controller.ptz("STOP"))
            self.ptz_buttons[cmd] = b
            ptz.addWidget(b)
        ptz.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.video, 1)
        layout.addLayout(ptz)
        layout.addWidget(self.status)

        if host:
            self.ip.setText(host)
            self._toggle_conn()

    # ------------------------------------------------------------------ acoes

    def _toggle_conn(self):
        if self.controller.client is not None:
            self.controller.stop()
            self.video.clear()
            self._set_connected(False)
            self.status.setText("Desconectado")
            return
        host = self.ip.text().strip()
        if not host:
            self.status.setText("Informe o IP da camera")
            return
        self.controller.start(host, self.password.text())
        self._set_connected(True)

    def _toggle_rec(self):
        self.status.setText(self.controller.toggle_recording(self.out_dir))

    def _rotate(self):
        self.video.rotation = (self.video.rotation + 90) % 360
        self.video.update()

    def _zoom(self, delta):
        self.video.zoom = min(MAX_ZOOM, max(MIN_ZOOM, self.video.zoom + delta))
        self.zoom_label.setText(f"{self.video.zoom:.1f}x")
        self.video.update()

    # ------------------------------------------------- zoom da camera (hold)

    def _zoom_press(self, zoom_in):
        # Espera o tempo de long-press: se o dedo soltar antes, e um toque
        # rapido (zoom digital, como sempre foi).
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda z=zoom_in: self._zoom_hold_begin(z))
        timer.start(400)
        self._zoom_hold_timer = timer

    def _zoom_hold_begin(self, zoom_in):
        self._zoom_held = zoom_in
        self._zoom_send(zoom_in)
        repeat = QTimer(self)
        repeat.timeout.connect(lambda z=zoom_in: self._zoom_send(z))
        repeat.start(400)
        self._zoom_repeat = repeat

    def _zoom_send(self, zoom_in):
        self.controller.ptz("ZOOM_IN" if zoom_in else "ZOOM_OUT")

    def _zoom_release(self, zoom_in):
        timer = getattr(self, "_zoom_hold_timer", None)
        if timer is not None:
            timer.stop()
            timer.deleteLater()
            self._zoom_hold_timer = None
        repeat = getattr(self, "_zoom_repeat", None)
        if repeat is not None:
            repeat.stop()
            repeat.deleteLater()
            self._zoom_repeat = None
        held = getattr(self, "_zoom_held", None)
        if held is None:
            self._zoom(ZOOM_STEP if zoom_in else -ZOOM_STEP)
        else:
            self.controller.ptz("ZOOM_STOP")
            self._zoom_held = None

    def _ptz_repeat(self, cmd):
        # autoRepeat so quando o botao continua pressionado; o click do
        # release (ja solto) nao repete.
        b = self.ptz_buttons.get(cmd)
        if b is not None and b.isDown():
            self.controller.ptz(cmd)

    # ---------------------------------------------------------------- callbacks

    def _on_state(self, msg):
        self.status.setText(msg)

    def _on_client_closed(self, client):
        # o cliente desistiu de reconectar: volta para "Conectar" e fecha a
        # gravacao, mantendo a mensagem de erro no status
        if client is not self.controller.client:
            return
        self.controller.stop()
        self.video.clear()
        self._set_connected(False)

    def _on_frame(self, img):
        self.video.set_image(img)

    def _on_au(self, nals, pts, arrived):
        self.controller.capture_csd(nals)
        # Decoder mais lento que a camera: em vez de acumular atraso na fila,
        # descarta e retoma no proximo keyframe (a gravacao recebe tudo).
        c = self.controller
        if time.monotonic() - arrived > MAX_DECODE_LAG:
            c.skip_to_key = True
        elif c.skip_to_key and any(16 <= HevcDepacketizer.nal_type(n) <= 21 for n in nals):
            c.skip_to_key = False
        if not c.skip_to_key:
            c.player.push(HevcDepacketizer.annexb(nals), pts)
        if self.controller.recording and self.controller.muxer:
            self.controller.muxer.add_access_unit(nals, pts)

    def _set_connected(self, connected):
        self.btn_conn.setText("Desconectar" if connected else "Conectar")
        self.btn_rec.setEnabled(connected)
        self.ip.setEnabled(not connected)
        for b in self.ptz_buttons.values():
            b.setEnabled(connected)

    def closeEvent(self, event):  # noqa: N802
        self.controller.stop()
        super().closeEvent(event)


def window_icon():
    """Icone do app (tambem usado pelo atalho do sistema)."""
    return QIcon(str(Path(__file__).with_name("icon.png")))


def run(host=None, password=""):
    app = QApplication([])
    app.setWindowIcon(window_icon())
    win = MainWindow(host, password)
    win.show()
    app.exec()
