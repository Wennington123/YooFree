"""Interface do YooFree desktop (PySide6): grade de cameras salvas."""

import datetime as dt
import math
import shutil
import sys
import threading
import time
import uuid
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import (
    QEvent,
    QMimeData,
    QRect,
    QObject,
    QPointF,
    QRectF,
    QSize,
    QUrl,
    QTimer,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QDrag,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import vault
from . import __version__, update
from .audio import AudioPlayer, alaw_to_pcm16
from .cameras import Camera, CameraStore, load_view, save_view
from .hevc import HevcDepacketizer
from .muxer import Mp4Muxer
from .onvif_ptz import OnvifPtz
from .dvrip import ACCOUNT_LOCKED, DEFAULT_PORT as DVRIP_PORT, PROFILE_DVRIP
from .dvrip_live import EXTRA, MAIN, DvripLiveClient
from .discovery import local_prefix
from .icons import icon
from .ui_scan import ScanDialog
from .ui_dvrip import DvripLink, PtzPanel, RecordsDialog
from .player import DecodeWorker, create_player
from .rtsp import (
    AUTH_FAILED,
    CONNECTING,
    DEFAULT_PATHS,
    FATAL,
    LIVE,
    NEED_PASSWORD,
    NOT_FOUND,
    PROFILE_RTSP,
    PROFILE_YOOSEE,
    RECONNECTING,
    STOP_KINDS,
    RtspClient,
    extract_password,
    fill_password,
    substream_path,
)

MIN_ZOOM, MAX_ZOOM, ZOOM_STEP = 1.0, 5.0, 0.5

STYLE = """
QWidget { background: #0E1116; color: #E7EAF0; font-size: 13px; }
QFrame#bar { background: #161C24; border: 1px solid #232C38; border-radius: 10px; }
QFrame#bar QWidget { background: transparent; }
QFrame#bar QLineEdit, QFrame#bar QComboBox, QFrame#bar QSpinBox {
    background: #0E1116; border: 1px solid #2A3543; border-radius: 6px;
    padding: 0 10px; min-height: 32px;
}
QFrame#bar QLineEdit:focus, QFrame#bar QComboBox:focus, QFrame#bar QSpinBox:focus {
    border-color: #7C6CF0;
}
QFrame#bar QLineEdit:disabled, QFrame#bar QComboBox:disabled { color: #6B7686; }
QComboBox QAbstractItemView { background: #161C24; selection-background-color: #2A3543; }
QFrame#bar QPushButton {
    background: #232C38; border: 0; border-radius: 6px;
    padding: 0 14px; min-height: 32px; font-weight: 600;
}
QFrame#bar QPushButton:hover { background: #2E3A49; }
QFrame#bar QPushButton:pressed { background: #3A485A; }
QFrame#bar QPushButton:disabled { background: #1B222C; color: #566072; }
QFrame#bar QPushButton#primary { background: #7C6CF0; color: #FFFFFF; min-width: 64px; }
QFrame#bar QPushButton#primary:hover { background: #8E80F5; }
QFrame#bar QPushButton#danger { color: #FF8A8A; }
QFrame#bar QPushButton#square { padding: 0; min-width: 32px; max-width: 32px; font-size: 16px; }
QFrame#bar QPushButton#wide { padding: 0 10px; min-width: 44px; font-size: 13px; }
QFrame#bar QCheckBox { spacing: 8px; }
QPushButton#version { border: none; background: transparent; color: #9BB0C4;
    text-align: left; padding: 4px 2px; font-size: 12px; }
QPushButton#version[update="true"] { color: #7CC4FF; font-weight: 600; }
QLabel#muted, QLabel#status { color: #9BB0C4; }
QLabel#title { font-size: 15px; font-weight: 700; }
QFrame#bar QLineEdit[alert="true"] { border: 2px solid #F5A524; }
QLabel#alert {
    background: #3A2A0B; color: #FFD27A; border: 1px solid #F5A524;
    border-radius: 8px; padding: 10px 12px; font-weight: 600;
}
QFrame#tile { background: #000000; border: 1px solid #1B222C; }
QFrame#tile[selected="true"] { border: 2px solid #7C6CF0; }
QFrame#bar QTreeWidget { border: 0; outline: 0; background: transparent; }
QTreeWidget::item { padding: 6px 2px; }
QTreeWidget::item:hover { background: #1F2833; }
QTreeWidget::item:selected { background: #2A3543; color: #FFFFFF; }
QPushButton#slot { background: #0B0E12; color: #3A485A; border: 1px solid #161C24; font-size: 22px; }
QPushButton#slot:hover { border-color: #7C6CF0; color: #E7EAF0; }
QFrame#bar QPushButton:checked { background: #7C6CF0; color: #FFFFFF; }
QPushButton#overlay {
    background: rgba(14, 17, 22, 200); color: #E7EAF0; border: 0; border-radius: 4px;
    padding: 3px 8px; font-size: 11px; font-weight: 600;
}
QPushButton#overlay:hover { background: #7C6CF0; color: #FFFFFF; }
QSlider::groove:horizontal { height: 4px; background: #2A3543; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #7C6CF0; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0; background: #E7EAF0; border-radius: 7px; }
QFrame#bar QDateEdit {
    background: #0E1116; border: 1px solid #2A3543; border-radius: 6px;
    padding: 0 10px; min-height: 32px; min-width: 120px;
}
QSpinBox::up-button, QSpinBox::down-button, QDateEdit::drop-down { width: 18px; border: 0; background: transparent; }
QFrame#bar QPushButton#link, QFrame#bar QPushButton#link:checked {
    background: transparent; color: #9BB0C4; text-align: left; padding: 0;
}
QFrame#bar QPushButton#link:hover { color: #E7EAF0; background: transparent; }
QToolTip, QFrame#bar QToolTip {
    background-color: #2A3543; color: #FFFFFF; border: 1px solid #7C6CF0; padding: 5px 8px;
}
QMenu { background: #161C24; border: 1px solid #2A3543; }
QMenu::item:selected { background: #2A3543; }
"""

# rotulo e cor do selo de estado em cada quadro
BADGES = {
    None: ("Parado", "#566072"),
    CONNECTING: ("Conectando…", "#F5A524"),
    LIVE: ("Ao vivo", "#3DD68C"),
    RECONNECTING: ("Offline", "#F25F5C"),
    NEED_PASSWORD: ("Senha necessária", "#F5A524"),
    AUTH_FAILED: ("Senha incorreta", "#F5A524"),
    NOT_FOUND: ("Caminho não encontrado", "#F25F5C"),
    FATAL: ("Erro", "#F25F5C"),
}
AUTH_KINDS = (NEED_PASSWORD, AUTH_FAILED)
SIDEBAR_OPEN, SIDEBAR_CLOSED = 230, 56
LAYOUTS = (0, 1, 4, 9, 16)  # 0 = automatico
AUTO_MIN_WIDTH = 320        # menor largura de quadro aceita no automatico
VIDEO_ASPECT = 16 / 9


def auto_shape(count, width, height, min_width=AUTO_MIN_WIDTH, aspect=VIDEO_ASPECT):
    """(colunas, linhas, por_pagina) que dao o maior quadro para count cameras
    na area width x height. Se nem o melhor chega a min_width, divide em paginas."""
    def best(k):
        out = None
        for cols in range(1, k + 1):
            rows = math.ceil(k / cols)
            fit = min(width / cols, height / rows * aspect)
            key = (round(fit, 3), -(cols * rows - k), -abs(cols / rows - width / height))  # maior quadro, menos vagas, forma da area
            if out is None or key > out[0]:
                out = (key, cols, rows)
        return out
    count = max(count, 1)
    for k in range(count, 0, -1):
        key, cols, rows = best(k)
        if key[0] >= min_width or k == 1:
            return cols, rows, k
CAMERA_MIME = "application/x-yoofree-camera"  # arrastar quadro: leva o id
MAX_LENSES = 8  # ChannelNum absurdo nao vira centenas de quadros


def default_output_dir() -> Path:
    """Pasta de gravacao, respeitando a convencao de cada sistema."""
    if sys.platform == "darwin":
        base = Path.home() / "Movies"        # ~/Movies/YooFree no macOS
    else:
        videos = Path.home() / "Videos"      # Linux/Windows
        base = videos if videos.is_dir() else Path.home()
    return base / "YooFree"


def _dot_icon(color):
    pix = QPixmap(12, 12)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(1, 1, 10, 10)
    painter.end()
    return QIcon(pix)


def _repolish(widget):
    # o Qt so reaplica seletores de propriedade depois do repolish
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class CameraList(QTreeWidget):
    """Lista lateral: cameras com varias lentes viram um grupo. Arrastar muda
    a ordem; quem decide o resultado e a janela (a arvore nao move sozinha)."""

    dropped = Signal(str, str, bool)  # id arrastado, id alvo, soltou depois

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setDragDropMode(QTreeWidget.InternalMove)
        self.setExpandsOnDoubleClick(False)

    def dropEvent(self, event):  # noqa: N802
        source = self.currentItem()
        pos = event.position().toPoint()
        target = self.itemAt(pos)
        # a arvore nao mexe nos itens: a lista e refeita a partir dos quadros
        event.setDropAction(Qt.IgnoreAction)
        event.accept()
        if source is None or target is None or source is target:
            return
        after = pos.y() > self.visualItemRect(target).center().y()
        args = (source.data(0, Qt.UserRole), target.data(0, Qt.UserRole), after)
        QTimer.singleShot(0, lambda: self.dropped.emit(*args))


class VideoWidget(QWidget):
    show_info = False  # tecla I: stream, resolucao e taxa nos quadros
    """Mostra o frame com fit + zoom + rotacao, e o selo da camera por cima."""

    clicked = Signal()
    doubleClicked = Signal()
    menuRequested = Signal(object)
    snapshotRequested = Signal()
    recordRequested = Signal()
    expandRequested = Signal()
    dragRequested = Signal()
    cameraDropped = Signal(str)  # id da camera solta sobre este quadro

    def __init__(self):
        super().__init__()
        self._image = None
        self._press = None
        self.setAcceptDrops(True)
        self.actions_bar = QWidget(self)
        self.actions_bar.setStyleSheet("background: transparent;")
        row = QHBoxLayout(self.actions_bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        buttons = []
        for text, signal in (("Foto", self.snapshotRequested),
                             ("Gravar", self.recordRequested),
                             ("Ampliar", self.expandRequested)):
            b = QPushButton(text)
            b.setObjectName("overlay")
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _=False, sig=signal: sig.emit())
            row.addWidget(b)
            buttons.append(b)
        self.btn_shot, self.btn_record, self.btn_zoomview = buttons
        self.actions_bar.hide()
        self.zoom = 1.0
        self.rotation = 0
        self.title = ""
        self.badge = BADGES[None]
        self.recording = False
        self.info = ""  # "Main 1920x1080 2.1 Mb/s"; so aparece com show_info
        self.setMinimumSize(160, 90)

    @property
    def image(self):
        return self._image

    def set_image(self, img):
        self._image = img
        self.update()

    def _place_actions(self):
        self.actions_bar.adjustSize()
        self.actions_bar.move(max(self.width() - self.actions_bar.width() - 8, 0), 8)

    def enterEvent(self, event):  # noqa: N802
        self.btn_shot.setEnabled(self._image is not None)
        self.btn_record.setEnabled(self._image is not None or self.recording)
        self.btn_record.setText("Parar" if self.recording else "Gravar")
        self._place_actions()
        self.actions_bar.show()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self.actions_bar.hide()
        super().leaveEvent(event)

    def resizeEvent(self, event):  # noqa: N802
        self._place_actions()
        super().resizeEvent(event)

    def clear(self):
        self._image = None
        self.update()

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._press = event.position().toPoint()
            self.clicked.emit()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._press is None or not event.buttons() & Qt.LeftButton:
            return
        if (event.position().toPoint() - self._press).manhattanLength() >= QApplication.startDragDistance():
            self._press = None
            self.dragRequested.emit()

    def mouseReleaseEvent(self, event):  # noqa: N802
        self._press = None

    def dragEnterEvent(self, event):  # noqa: N802
        if event.mimeData().hasFormat(CAMERA_MIME):
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802
        if event.mimeData().hasFormat(CAMERA_MIME):
            event.acceptProposedAction()
            self.cameraDropped.emit(bytes(event.mimeData().data(CAMERA_MIME)).decode())

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.doubleClicked.emit()

    def contextMenuEvent(self, event):  # noqa: N802
        self.clicked.emit()
        self.menuRequested.emit(event.globalPos())

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.black)
        if self._image is None:
            painter.setPen(QColor("#566072"))
            painter.drawText(self.rect(), Qt.AlignCenter, self.badge[0])
        else:
            painter.save()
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
            painter.restore()
        self._paint_overlay(painter)

    def _paint_overlay(self, painter):
        painter.setRenderHint(QPainter.Antialiasing, True)
        font = QFont(self.font())
        font.setPointSizeF(max(font.pointSizeF() - 1, 9))
        font.setBold(True)
        painter.setFont(font)
        fm = painter.fontMetrics()

        def pill(x, y, text, dot=None):
            pad = 8
            dot_w = 12 if dot else 0
            r = QRectF(x, y, fm.horizontalAdvance(text) + 2 * pad + dot_w, fm.height() + 6)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(14, 17, 22, 190))
            painter.drawRoundedRect(r, 6, 6)
            if dot:
                painter.setBrush(QColor(dot))
                painter.drawEllipse(QPointF(r.x() + pad + 3, r.center().y()), 4, 4)
            painter.setPen(QColor("#E7EAF0"))
            painter.drawText(r.adjusted(pad + dot_w, 0, -pad, 0), Qt.AlignVCenter, text)
            return r

        if self.title:
            pill(8, 8, self.title)
        label, color = self.badge
        pill(8, self.height() - fm.height() - 14, label, dot=color)
        if self.show_info and self.info:
            pill(8, 8 + fm.height() + 12 if self.title else 8, self.info)
        if self.recording:
            text = "REC"
            x = self.width() - fm.horizontalAdvance(text) - 36
            pill(x, 8, text, dot="#F25F5C")


CHECKING = "Verificando…"

# o leve costuma ser 640x360 a menos de 1 Mb/s: borra ate em quadro menor que ele,
# entao o principal entra a partir de 75% da largura do leve e so sai abaixo de 60%
QUALITY_MODES = (
    ("perf", "Fluidez", "Grade sempre no stream leve: usa menos CPU e rede"),
    ("auto", "Automático", "Stream principal só quando o quadro é grande o bastante"),
    ("quality", "Qualidade", "Grade sempre no stream principal: imagem mais nítida, mais pesado"),
)
SUB_UP = 0.75
SUB_DOWN = 0.6


class CameraSession(QObject):
    """Uma camera: cliente RTSP + decoder em thread propria + gravacao.

    Threads: o RTSP entrega o AU na propria thread; ali ele vai para o muxer
    (gravacao nao perde quadro se o decoder atrasar) e para a fila limitada do
    DecodeWorker. So o quadro pronto (o mais recente) chega na UI.
    """

    stateChanged = Signal(int, str, str)  # (geracao, kind, msg)
    frameAvailable = Signal()
    message = Signal(str)
    _codecKnown = Signal(int, str)
    _audioReady = Signal(int, object, int)  # (geracao, PCM, taxa)

    def __init__(self, name, parent=None):
        super().__init__(parent)
        self.hidden = False     # fora da pagina atual: recebe e grava, nao decodifica
        self._need_key = False
        self.name = name
        self.player = create_player()
        # DirectConnection: roda na thread do decoder; so guarda o ultimo quadro
        self.player.frameReady.connect(self._on_decoded, Qt.DirectConnection)
        self.player.error.connect(self.message)
        self._codecKnown.connect(self._on_codec)
        self.audible = False    # decidido pela janela; vale tambem apos reconectar
        self.audio = AudioPlayer(self)
        self._audioReady.connect(self._play_audio, Qt.QueuedConnection)
        self.client = None
        self.onvif = None
        self.worker = None
        self.codec = None
        self.path = None
        self._gen = 0
        self._old_clients = []
        self._img_lock = threading.Lock()
        self._latest = None
        self._frame_pending = False
        self._rec_lock = threading.Lock()
        self.bytes_in = 0  # total recebido (so leitura de taxa na UI)
        self.muxer = None
        self.vps = self.sps = self.pps = None

    # --------------------------------------------------------------- ciclo

    def start(self, host, port, path, user, password, profile, allow_empty=False, channel=0):
        """profile dvrip: path e o stream ("Main"/"Extra1") e channel a lente;
        allow_empty so quando o usuario marcou "Câmera sem senha"."""
        self.stop()
        self._gen += 1
        gen = self._gen
        self.path = path
        self.vps = self.sps = self.pps = None
        self.worker = DecodeWorker(self.player, self.name)
        callbacks = dict(
            on_access_unit=lambda nals, pts, g=gen: self._on_au(g, nals, pts),
            on_state=lambda kind, msg, g=gen: self._emit_state(g, kind, msg),
            on_codec=lambda codec, g=gen: self._codecKnown.emit(g, codec),
        )
        if profile == PROFILE_DVRIP:
            callbacks["on_audio_frame"] = (
                lambda payload, rate, g=gen: self._on_audio(g, payload, rate))
            self.client = DvripLiveClient(
                host, port=port, stream=path or MAIN, password=password, user=user,
                allow_empty=allow_empty, name=self.name, channel=channel, **callbacks,
            )
        else:
            self.client = RtspClient(
                host,
                port=port,
                path=path,
                password=password,
                user=user,
                profile=profile,
                name=self.name,
                **callbacks,
            )
            if profile == PROFILE_YOOSEE:
                self.onvif = OnvifPtz(host, username=user, password=password)
                self.onvif.probe()
        self.client.start()

    def stop(self):
        """Para sem bloquear na rede; o decoder sai na hora (join curto)."""
        self._gen += 1
        self.stop_recording()
        if self.client is not None:
            self.client.stop()
            self._old_clients.append(self.client)
            self.client = None
        if self.onvif is not None:
            self.onvif.shutdown()
            self.onvif = None
        self._old_clients = [c for c in self._old_clients if c.alive]
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        self.player.stop()  # depois do join do worker: nada mais faz push
        self.audio.stop()
        self.codec = None

    def join(self, deadline):
        """Espera as threads RTSP sairem (no maximo ate o deadline)."""
        for c in self._old_clients:
            c.join(max(0.0, deadline - time.time()))
        self._old_clients = [c for c in self._old_clients if c.alive]
        return not self._old_clients

    @property
    def started(self):
        return self.client is not None

    @property
    def active(self):
        return self.client is not None and self.client.alive

    def threads_alive(self):
        alive = [c for c in self._old_clients if c.alive]
        if self.client is not None and self.client.alive:
            alive.append(self.client)
        return len(alive) + (1 if self.worker is not None and self.worker.alive else 0)

    def ptz(self, cmd):
        onvif = self.onvif
        if onvif is not None and onvif.available:
            # ONVIF primeiro (firmware 40.01.27 aceita ContinuousMove e fecha
            # nos outros metodos); se falhar, repete pelo RTSP (issue #31).
            onvif.send(cmd, on_fail=lambda: self._ptz_fallback(cmd, onvif))
        elif self.client is not None:
            self.client.send_ptz(cmd)

    def _ptz_fallback(self, cmd, onvif):
        if onvif is not self.onvif:
            return
        onvif.available = False
        client = self.client
        if client is not None:
            client.send_ptz(cmd)

    # ------------------------------------------------------------ callbacks

    def _emit_state(self, gen, kind, msg):
        if gen == self._gen:
            if kind == RECONNECTING:
                with self._rec_lock:
                    if self.muxer is not None:
                        self.muxer.wait_for_next_keyframe()
            self.stateChanged.emit(gen, kind, msg)

    def _on_codec(self, gen, codec):
        # thread da UI: o start do player (GStreamer cria QTimer) fica aqui
        if gen != self._gen or self.worker is None or codec == self.codec:
            return
        if self.codec is not None and codec != self.codec:
            # codec mudou (reconexao ou reversao do palpite): decoder e CSD novos
            self.stop_recording()
            self.vps = self.sps = self.pps = None
            self.worker.stop()
            self.player.stop()
            self.worker = DecodeWorker(self.player, self.name)
        self.codec = codec
        self.player.start(codec)
        self.worker.set_ready()

    def _on_au(self, gen, nals, pts):
        # thread RTSP
        client, worker = self.client, self.worker
        if gen != self._gen or client is None or worker is None:
            return
        self.bytes_in += sum(len(n) for n in nals)
        codec = client.codec
        keyframe = client.is_keyframe(nals)
        with self._rec_lock:
            self._capture_csd(nals, codec)
            # A camera manda VPS/SPS/PPS em AUs proprios antes do IDR (sem
            # NAL de keyframe). O DecodeWorker descarta esses AUs enquanto
            # espera o primeiro IDR, entao o decoder ficaria sem CSD e a tela
            # preta mesmo conectada. Reanexa o CSD capturado no keyframe,
            # como o VideoDecoder.feed do Android faz via configure().
            coded = self._attach_csd(nals, codec) if keyframe else nals
            if self.muxer is not None:
                try:
                    self.muxer.add_access_unit(nals, pts)
                except OSError as e:
                    self.muxer = None
                    self.message.emit(f"Gravação interrompida: {e.strerror or e}")
        if self.hidden:
            self._need_key = True
            return
        if self._need_key:
            if not keyframe:
                return
            self._need_key = False
        worker.put(HevcDepacketizer.annexb(coded), pts, keyframe)

    def set_audible(self, on):
        if on == self.audible:
            return
        self.audible = on
        if not on:
            self.audio.stop()

    def _on_audio(self, gen, payload, sample_rate):
        # thread do cliente
        if gen == self._gen and self.audible:
            self._audioReady.emit(gen, alaw_to_pcm16(payload), sample_rate)

    def _play_audio(self, gen, pcm, sample_rate):
        # confere de novo: o que ja estava na fila nao pode reabrir a saida
        if gen == self._gen and self.audible:
            self.audio.feed(pcm, sample_rate)

    def _on_decoded(self, img):
        # thread do decoder: guarda so o ultimo; um aviso pendente por vez
        with self._img_lock:
            self._latest = img
            if self._frame_pending:
                return
            self._frame_pending = True
        self.frameAvailable.emit()

    def take_frame(self):
        with self._img_lock:
            img, self._latest = self._latest, None
            self._frame_pending = False
        return img

    # ------------------------------------------------------------ gravacao

    @property
    def recording(self):
        return self.muxer is not None

    def _capture_csd(self, nals, codec):
        if codec == "h264":
            for n in nals:
                if not n:
                    continue
                t = n[0] & 0x1F
                if t == 7:
                    self.sps = n
                elif t == 8:
                    self.pps = n
            return
        if codec != "hevc":
            return
        for n in nals:
            if len(n) < 2:
                continue
            t = HevcDepacketizer.nal_type(n)
            if t == 32:
                self.vps = n
            elif t == 33:
                self.sps = n
            elif t == 34:
                self.pps = n

    def _attach_csd(self, nals, codec):
        """Prepend no keyframe os parametros que vieram em AUs anteriores."""
        if codec == "h264":
            present = {n[0] & 0x1F for n in nals if n}
            wanted = ((7, self.sps), (8, self.pps))
        elif codec == "hevc":
            present = {HevcDepacketizer.nal_type(n) for n in nals if len(n) >= 2}
            wanted = ((32, self.vps), (33, self.sps), (34, self.pps))
        else:
            return nals
        missing = [nal for t, nal in wanted if nal and t not in present]
        return missing + list(nals) if missing else nals

    def stop_recording(self):
        with self._rec_lock:
            muxer, self.muxer = self.muxer, None
        if muxer is not None:
            muxer.close()
            return muxer
        return None

    def toggle_recording(self, out_dir: Path):
        done = self.stop_recording()
        if done is not None:
            return f"Gravação salva: {Path(done.path).name} ({done.sample_count} quadros)"
        if self.client is None:
            return "Conecte a câmera para gravar"
        codec = self.client.codec
        with self._rec_lock:
            if codec == "h264":
                ready = bool(self.sps and self.pps)
            else:
                ready = bool(self.vps and self.sps and self.pps)
            if not ready:
                return "Aguarde o vídeo iniciar para gravar"
            out_dir.mkdir(parents=True, exist_ok=True)
            name = "YooFree_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S") + ".mp4"
            self.muxer = Mp4Muxer(
                out_dir / name,
                self.vps if codec != "h264" else None,
                self.sps,
                self.pps,
                avc=codec == "h264",
            )
        return f"Gravando: {name}"


class CameraTile(QFrame):
    """Quadro da grade: video + estado de uma camera."""

    firstFrame = Signal(object)  # primeiro quadro inteiro enquanto split == ""

    def __init__(self, cam, password="", adhoc=False):
        super().__init__()
        self.setObjectName("tile")
        self.cam = cam
        self.password = password  # so em memoria
        self.adhoc = adhoc        # aberta via --host, ainda nao salva
        self.kind = None
        self.msg = "Parado"
        self.rejected = None      # senha recusada nesta sessao (nao repetir)
        self.sub_failed = False   # substream deu 404: fica no principal
        self.raw_path = None      # caminho em uso (com {senha}, sem a senha)
        self.waiting = None       # lente irma cujo primeiro login esta quadro espera
        self.shape_checked = False
        self.sizes = {}           # caminho -> (largura, altura) do que a camera mandou
        self._rate = (time.monotonic(), 0, 0.0)  # (t, bytes, Mb/s)
        self.video = VideoWidget()
        self.session = CameraSession(cam.label, self)
        self.session.frameAvailable.connect(self._on_frame)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.addWidget(self.video)
        self.refresh()

    def set_selected(self, on):
        self.setProperty("selected", on)
        _repolish(self)

    def set_state(self, kind, msg):
        self.kind, self.msg = kind, msg
        self.refresh()

    def refresh(self):
        self.video.title = self.cam.label
        self.video.badge = BADGES.get(self.kind, BADGES[None])
        self.video.recording = self.session.recording
        self.video.update()

    def _on_frame(self):
        img = self.session.take_frame()
        if img is None:
            return
        dvrip = self.cam.profile == PROFILE_DVRIP
        if self.raw_path:
            self.sizes[self.raw_path] = (img.width(), img.height())
            self._update_info(img.width(), img.height())
        if dvrip and self.cam.split == "" and not self.shape_checked:
            self.shape_checked = True
            self.firstFrame.emit(img)  # pode decidir o split antes do recorte abaixo
        if dvrip and self.cam.split in ("top", "bottom"):
            # so o que aparece (e a foto); a gravacao segue com o video inteiro
            w, h = img.width(), img.height()
            top = self.cam.split == "top"
            img = img.copy(0, 0 if top else h // 2, w, h // 2 if top else h - h // 2)
        self.video.set_image(img)


    def _update_info(self, w, h):
        now, total = time.monotonic(), self.session.bytes_in
        t0, b0, mbps = self._rate
        if now - t0 >= 2 or total < b0:
            mbps = max(total - b0, 0) * 8 / max(now - t0, 1e-3) / 1e6
            self._rate = (now, total, mbps)
        name = self.raw_path if self.cam.profile == PROFILE_DVRIP else (
            "Leve" if self.raw_path != self.cam.effective_path() else "Principal")
        self.video.info = f"{name} {w}×{h} · {mbps:.1f} Mb/s"


class CameraDialog(QDialog):
    """Adicionar/editar camera. A senha vai para o cofre, nunca para o arquivo."""

    DELETE = 2

    def __init__(self, parent, cam=None, has_password=False, alert=None, rejected=None,
                 prefill=None):
        super().__init__(parent)
        self.editing = cam is not None
        # cadastro novo: Yoosee na 554 (padroes de Camera); a busca preenche o tipo
        self.cam = cam or prefill or Camera()
        self.rejected = rejected
        self._has_password = has_password
        self.setWindowTitle("Editar câmera" if self.editing else "Adicionar câmera")
        self.setStyleSheet(STYLE)
        self.setMinimumWidth(520)
        self.new_password = None
        self.remember = False

        box = QFrame()
        box.setObjectName("bar")
        form = QFormLayout(box)
        form.setContentsMargins(14, 14, 14, 14)
        form.setSpacing(10)
        self.name = QLineEdit(self.cam.name)
        self.name.setPlaceholderText("opcional, ex.: Sala")
        self.host = QLineEdit(self.cam.host or local_prefix())
        self.host.setPlaceholderText("IP da câmera (ex.: 192.168.1.2)")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(self.cam.port or 554)
        # XMEye/iCSee = DVRIP (34567, como o app); RTSP padrao (554);
        # Yoosee/GW = fluxo proprio (sem DESCRIBE)
        self.profile = QComboBox()
        self.profile.addItem("Yoosee", PROFILE_YOOSEE)
        self.profile.addItem("XMEye / iCSee", PROFILE_DVRIP)
        self.profile.addItem("RTSP", PROFILE_RTSP)
        self.profile.setCurrentIndex(max(self.profile.findData(self.cam.profile), 0))
        # caminho RTSP nao aparece na tela: sai do tipo de camera (um caminho
        # proprio ja salvo e preservado)
        self.path = QLineEdit(self.cam.path or DEFAULT_PATHS[PROFILE_RTSP], self)
        self.path.hide()
        self.user = QLineEdit(self.cam.user or "admin")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.textEdited.connect(lambda _: self._mark_password(False))
        self.eye = self.password.addAction(icon("eye", "#9BB0C4"), QLineEdit.TrailingPosition)
        self.eye.setToolTip("Mostrar senha")
        self.eye.triggered.connect(self._toggle_password)
        self.remember_box = QCheckBox("Lembrar a senha no cofre do sistema")
        self.vault_note = QLabel()
        self.vault_note.setObjectName("muted")
        self.vault_note.setWordWrap(True)
        if vault.available():
            self.remember_box.setChecked(True)
        else:
            self.remember_box.setEnabled(False)
            self.vault_note.setText(
                "Cofre do sistema indisponível: a senha vale so ate fechar o app."
            )
        self.vault_note.setVisible(bool(self.vault_note.text()))
        self.substream = QCheckBox("Permitir stream leve na grade (desmarque para sempre usar o principal)")
        self.substream.setChecked(self.cam.substream)
        # so o usuario marca: o app nunca tenta senha vazia sozinho
        self.no_password = QCheckBox("Câmera sem senha (admin vazio de fábrica)")
        self.no_password.setChecked(self.cam.no_password)
        self.no_password.toggled.connect(lambda _: self._on_profile())

        form.addRow("Nome", self.name)
        form.addRow("IP", self.host)
        form.addRow("Porta", self.port)
        form.addRow("Usuário", self.user)
        form.addRow("Senha", self.password)
        form.addRow("", self.no_password)
        form.addRow("Tipo de câmera", self.profile)
        form.addRow("", self.remember_box)
        form.addRow("", self.vault_note)
        form.addRow("", self.substream)

        self.alert = QLabel()
        self.alert.setObjectName("alert")
        self.alert.setWordWrap(True)
        self.alert.hide()

        buttons = QFrame()
        buttons.setObjectName("bar")
        row = QHBoxLayout(buttons)
        if self.editing:
            delete = QPushButton("Excluir")
            delete.setObjectName("danger")
            delete.setAutoDefault(False)  # Enter nao pode excluir
            delete.clicked.connect(self._delete)
            row.addWidget(delete)
        row.addStretch(1)
        cancel = QPushButton("Cancelar")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        save = QPushButton("Salvar")
        save.setObjectName("primary")
        save.setDefault(True)
        save.clicked.connect(self._save)
        row.addWidget(cancel)
        row.addWidget(save)

        box.setMinimumWidth(496)
        layout = QVBoxLayout(self)
        # a janela acompanha o conteudo ao abrir/fechar as opcoes avancadas
        layout.setSizeConstraint(QLayout.SetFixedSize)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(self.alert)
        layout.addWidget(box)
        layout.addWidget(buttons)

        self.profile.currentIndexChanged.connect(self._on_type_chosen)
        self._on_profile()
        if self.editing:
            self.password.setFocus()
        elif prefill is not None:
            self.password.setFocus()  # IP e tipo ja vieram da busca
        else:
            self.host.setFocus()
            # o Qt seleciona tudo ao mostrar: digitar apagaria o prefixo da rede
            QTimer.singleShot(0, lambda: self.host.end(False))
        if alert:
            self._show_alert(alert)
            self._mark_password(True)
            self.password.setFocus()

    def _toggle_password(self):
        show = self.password.echoMode() == QLineEdit.Password
        self.password.setEchoMode(QLineEdit.Normal if show else QLineEdit.Password)
        self.eye.setIcon(icon("eye_off" if show else "eye", "#9BB0C4"))
        self.eye.setToolTip("Ocultar senha" if show else "Mostrar senha")

    def _profile(self):
        return self.profile.currentData()

    def _on_type_chosen(self):
        self.port.setValue(DVRIP_PORT if self._profile() == PROFILE_DVRIP else 554)
        self._on_profile()

    def _no_password(self):
        return self._profile() == PROFILE_DVRIP and self.no_password.isChecked()

    def _on_profile(self):
        profile = self._profile()
        dvrip = profile == PROFILE_DVRIP
        xm = dvrip or (profile == PROFILE_RTSP
                       and substream_path(self.path.text().strip()) is not None)
        self.substream.setVisible(xm)
        self.no_password.setVisible(dvrip)
        empty = self._no_password()
        self.password.setEnabled(not empty)
        self.remember_box.setVisible(not empty)
        if empty:
            self.password.clear()
            self.password.setPlaceholderText("sem senha")
        elif self._has_password and not self.cam.no_password:
            self.password.setPlaceholderText("salva — deixe vazio para manter")
        else:
            self.password.setPlaceholderText(
                "senha (opcional)" if profile == PROFILE_YOOSEE else "senha (obrigatória)"
            )

    def _show_alert(self, text):
        self.alert.setText("🔒 " + text)
        self.alert.show()

    def _mark_password(self, on):
        self.password.setProperty("alert", on)
        _repolish(self.password)

    def _delete(self):
        ok = QMessageBox.question(
            self, "Excluir câmera",
            f"Excluir \"{self.cam.label}\"? A senha salva no cofre também será apagada.",
        )
        if ok == QMessageBox.Yes:
            self.done(self.DELETE)

    def _save(self):
        host = self.host.text().strip()
        if not host or host.endswith(".") or any(c.isspace() for c in host):
            self._show_alert("Informe o IP completo da câmera.")
            self.host.setFocus()
            return
        profile = self._profile()
        if self.port.value() == DVRIP_PORT and profile != PROFILE_DVRIP:
            self._show_alert(
                "34567 é a porta do iCSee/VMS: escolha o tipo “XMEye / iCSee”, "
                "ou use 554 para RTSP."
            )
            return
        no_pw = self._no_password()
        pw = "" if no_pw else self.password.text()
        path = ""
        if profile == PROFILE_RTSP:
            path, found = extract_password(self.path.text().strip())
            if not path.isascii() or any(c.isspace() for c in path):
                self._show_alert("O caminho RTSP tem caracteres inválidos.")
                return
            if found is not None:
                if pw and pw != found:
                    self._show_alert(
                        "A senha no caminho difere do campo Senha. Deixe so uma."
                    )
                    return
                pw = found  # vai para o cofre; o caminho fica com {senha}
        stored_path = path if path != DEFAULT_PATHS[PROFILE_RTSP] else ""
        user = self.user.text().strip() or "admin"
        # outro endereco, usuario ou caminho e uma tentativa diferente
        target_changed = (
            host != self.cam.host
            or self.port.value() != self.cam.port
            or user != self.cam.user
            or profile != self.cam.profile
            or stored_path != self.cam.path
            or no_pw != self.cam.no_password  # outra credencial
        )
        # rejected "" = o login sem senha foi o recusado
        if (pw or no_pw) and pw == self.rejected and not target_changed:
            self._show_alert(
                ("A câmera recusou o login sem senha. " if no_pw else
                 "Essa e a senha que a câmera acabou de recusar. ")
                + "Repetir pode bloquear a conta: confira antes."
            )
            self._mark_password(True)
            return
        creds_changed = bool(pw) or target_changed
        if self.cam.auth_failed and not creds_changed:
            self._show_alert("A câmera recusou a senha salva: digite a senha de novo.")
            self._mark_password(True)
            return
        self.result_cam = replace(
            self.cam,
            name=self.name.text().strip(),
            host=host,
            port=self.port.value(),
            profile=profile,
            path=stored_path,
            user=user,
            substream=self.substream.isChecked(),
            auth_failed=self.cam.auth_failed and not creds_changed,
            dvrip_failed=self.cam.dvrip_failed and not creds_changed,
            no_password=no_pw,
        )
        # sem senha: limpa a da memoria e nao guarda nada no cofre
        self.new_password = "" if no_pw else (pw or None)
        self.remember = (not no_pw and self.remember_box.isEnabled()
                         and self.remember_box.isChecked())
        self.accept()


class MainWindow(QWidget):
    _update_done = Signal(object, bool)  # (versao, url) ou None, pedido manual
    _install_progress = Signal(int)
    _install_done = Signal(str, str, str)  # app novo, pasta temporaria, erro ("" se ok)

    def __init__(self, host=None, password="", profile=PROFILE_YOOSEE, path=None,
                 port=554, store=None):
        super().__init__()
        self.setWindowTitle("YooFree")
        # no macOS a dica so aparece com a janela em foco, sem isto
        self.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.resize(1100, 760)
        self.setStyleSheet(STYLE)
        self.out_dir = default_output_dir()
        self.store = store or CameraStore()
        self.store.load()
        self.tiles = []
        self.slots = []
        self.links = {}
        self._old_links = []
        view = load_view(self.store.dir)
        self.layout_n = view.get("layout") if view.get("layout") in LAYOUTS else 0
        self._shape = None  # (por_pagina, colunas) do automatico, p/ reagir so se mudar
        self.collapsed = set(view.get("collapsed") or [])
        self._sidebar_shape, self._items = None, {}
        self.page = 0
        self.selected = None
        self.expanded = None
        self.listening = None  # camera que o usuario mandou tocar na grade

        self.sidebar = QFrame()
        self.sidebar.setObjectName("bar")
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(8, 8, 8, 8)
        side_top = QHBoxLayout()
        self.side_title = QLabel("Câmeras")
        self.side_title.setObjectName("title")
        self.btn_side = QPushButton()
        self.btn_side.setObjectName("square")
        self.btn_side.clicked.connect(self._toggle_sidebar)
        side_top.addWidget(self.side_title, 1)
        side_top.addWidget(self.btn_side)
        self.cam_list = CameraList()
        self.cam_list.dropped.connect(self._list_drop)
        self.cam_list.itemExpanded.connect(lambda item: self._group_toggled(item, False))
        self.cam_list.itemCollapsed.connect(lambda item: self._group_toggled(item, True))
        self.cam_list.setIconSize(QSize(12, 12))
        self.cam_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cam_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.cam_list.itemClicked.connect(self._list_clicked)
        self.cam_list.itemDoubleClicked.connect(self._list_double_clicked)
        self.cam_list.customContextMenuRequested.connect(self._list_menu)
        side.addLayout(side_top)
        side.addWidget(self.cam_list, 1)
        self.version_btn = QPushButton()
        self.version_btn.setObjectName("version")
        self.version_btn.setFlat(True)
        self.version_btn.setCursor(Qt.PointingHandCursor)
        self.version_btn.setContextMenuPolicy(Qt.CustomContextMenu)
        self.version_btn.clicked.connect(self._version_clicked)
        self.version_btn.customContextMenuRequested.connect(self._version_menu)
        side.addWidget(self.version_btn)
        self.check_updates = view.get("check_updates") is not False
        self.update_info = self._stored_update(view)
        self._update_done.connect(self._on_update_done)
        self._update_msg = ""
        self._installing = False
        self._install_bundle = None
        self._install_progress.connect(self._on_install_progress)
        self._install_done.connect(self._on_install_done)
        self.sidebar_open = view.get("sidebar_open") is not False
        saved = view.get("quality")
        self.quality = saved if saved in {m[0] for m in QUALITY_MODES} else "auto"
        self.quality_box = QComboBox()
        for key, label, tip in QUALITY_MODES:
            self.quality_box.addItem(label, key)
            self.quality_box.setItemData(self.quality_box.count() - 1, tip, Qt.ToolTipRole)
        self.quality_box.setCurrentIndex(self.quality_box.findData(self.quality))
        self.quality_box.setToolTip("Qualidade da grade: fluidez, automático ou qualidade de imagem")
        self.quality_box.currentIndexChanged.connect(self._set_quality)

        self.btn_back = self._tool("back", "Voltar à grade (Esc)", lambda: self._expand(None))
        self.layout_buttons = {}
        for n in LAYOUTS:
            b = QPushButton(str(n) if n else "Auto")
            b.setObjectName("square")
            b.setCheckable(True)
            if not n:
                b.setObjectName("wide")  # "Auto" nao cabe nos 32 px dos quadrados
            b.setToolTip(f"Mostrar {n} por vez" if n else
                         "Automático: ajusta linhas e colunas ao tamanho da janela")
            b.clicked.connect(lambda _=False, v=n: self._set_layout(v))
            self.layout_buttons[n] = b
        self.btn_full = self._tool("full", "Tela cheia (F)", self._toggle_fullscreen)
        self.btn_add = self._tool("add", "Adicionar câmera", self._add_camera)
        self.btn_add.setObjectName("primary")
        self.btn_scan = self._tool("scan", "Procurar câmeras na rede", self._scan_network)

        self.alert = QLabel()
        self.alert.setObjectName("alert")
        self.alert.setWordWrap(True)
        self.alert.setTextFormat(Qt.RichText)
        self.alert.linkActivated.connect(lambda _: self._edit_selected())
        self.alert.hide()

        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(2)
        self.empty = QLabel("Nenhuma câmera ainda. Clique em “Adicionar câmera”.")
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignCenter)

        # barra de ferramentas: age na camera selecionada
        self.btn_conn = self._tool("connect", "Conectar", self._toggle_conn)
        self.btn_edit = self._tool("edit", "Editar câmera", self._edit_selected)
        self.btn_rec = self._tool("record", "Gravar", self._toggle_rec)
        self.btn_rotate = self._tool("rotate", "Girar", self._rotate)
        self.btn_zoom_out = self._tool("zoom_out", "Diminuir zoom")
        self.btn_zoom_in = self._tool("zoom_in", "Aumentar zoom")
        # Toque rapido = zoom digital da tela (como antes); segurar = zoom da
        # CAMERA (ZOOM_OUT/ZOOM_IN repetidos, ZOOM_STOP ao soltar) — issue #29.
        for btn, zoom_in in ((self.btn_zoom_in, True), (self.btn_zoom_out, False)):
            btn.pressed.connect(lambda z=zoom_in: self._zoom_press(z))
            btn.released.connect(lambda z=zoom_in: self._zoom_release(z))
        self.zoom_label = QLabel("1.0x")
        self.zoom_label.setObjectName("muted")
        self.zoom_label.setMinimumWidth(32)
        self.zoom_label.setAlignment(Qt.AlignCenter)

        self.ptz_box = QWidget()
        ptz = QHBoxLayout(self.ptz_box)
        ptz.setContentsMargins(0, 0, 0, 0)
        self.ptz_buttons = {}
        for label, cmd, tip in (("←", "LEFT", "Mover para a esquerda"), ("↑", "UP", "Mover para cima"),
                                ("↓", "DOWN", "Mover para baixo"), ("→", "RIGHT", "Mover para a direita")):
            b = QPushButton(label)
            b.setObjectName("square")
            b.setToolTip(tip)
            # Ciclo de pressionar/soltar (issue #29): o comando sai no pressed
            # e repete no autoRepeat enquanto o botao fica segurado; o
            # released manda o STOP. Antes so saia no clicked (ACTION_UP).
            b.setAutoRepeat(True)
            b.setAutoRepeatDelay(400)
            b.setAutoRepeatInterval(400)
            b.pressed.connect(lambda c=cmd: self._ptz(c))
            b.clicked.connect(lambda _=False, c=cmd: self._ptz_repeat(c))
            b.released.connect(lambda: self._ptz("STOP"))
            self.ptz_buttons[cmd] = b
            ptz.addWidget(b)

        tools_bar = QFrame()
        tools_bar.setObjectName("bar")
        tools = QHBoxLayout(tools_bar)
        tools.addWidget(self.btn_back)
        tools.addWidget(self.btn_conn)
        tools.addWidget(self.btn_edit)
        tools.addWidget(self.ptz_box)
        self.btn_ptz = self._tool("ptz", "Controle PTZ")
        self.btn_ptz.setCheckable(True)
        self.btn_ptz.toggled.connect(lambda _: self._refresh_ptz())
        self.btn_sd = self._tool("sd", "Gravações do cartão SD", self._open_records)
        tools.addWidget(self.btn_ptz)
        tools.addWidget(self.btn_sd)
        self.btn_sound = self._tool("sound_off", "Ouvir (M)", self._toggle_sound)
        tools.addWidget(self.btn_sound)
        tools.addStretch(1)
        self.pager = QWidget()
        pages = QHBoxLayout(self.pager)
        pages.setContentsMargins(0, 0, 0, 0)
        prev_page, next_page = QPushButton("‹"), QPushButton("›")
        for b, step in ((prev_page, -1), (next_page, 1)):
            b.setObjectName("square")
            b.setToolTip("Página anterior" if step < 0 else "Próxima página")
            b.clicked.connect(lambda _=False, d=step: self._turn_page(d))
        self.page_label = QLabel()
        self.page_label.setObjectName("muted")
        pages.addWidget(prev_page)
        pages.addWidget(self.page_label)
        pages.addWidget(next_page)
        tools.addWidget(self.pager)
        tools.addStretch(1)
        tools.addWidget(self.btn_rec)
        tools.addWidget(self.btn_rotate)
        tools.addWidget(self.btn_zoom_out)
        tools.addWidget(self.zoom_label)
        tools.addWidget(self.btn_zoom_in)
        tools.addSpacing(16)
        tools.addWidget(self.quality_box)
        tools.addSpacing(8)
        for b in self.layout_buttons.values():
            tools.addWidget(b)
        tools.addWidget(self.btn_full)
        tools.addSpacing(8)
        tools.addWidget(self.btn_scan)
        tools.addWidget(self.btn_add)

        self.status = QLabel("Parado")
        self.status.setObjectName("status")

        root = QHBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 6)
        root.setSpacing(8)
        root.addWidget(self.sidebar)
        layout = QVBoxLayout()
        root.addLayout(layout, 1)
        layout.setSpacing(6)
        layout.addWidget(self.alert)
        self.ptz_panel = PtzPanel()
        self.ptz_panel.hide()
        video_row = QHBoxLayout()
        video_row.addWidget(self.grid_host, 1)
        video_row.addWidget(self.empty, 1)
        video_row.addWidget(self.ptz_panel)
        layout.addLayout(video_row, 1)
        layout.addWidget(tools_bar)
        layout.addWidget(self.status)
        self.tools_bar = tools_bar
        self.root_layout = root

        self._apply_sidebar()
        QShortcut(QKeySequence("Ctrl+B"), self, activated=self._toggle_sidebar)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self._escape)
        QShortcut(QKeySequence("F"), self, activated=self._toggle_fullscreen)
        QShortcut(QKeySequence("I"), self, activated=self._toggle_info)
        QShortcut(QKeySequence("M"), self, activated=self._toggle_sound)
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(800)
        self._resize_timer.timeout.connect(self._update_streams)
        # botoes seguem o estado das threads (que param sozinhas em erro fatal)
        self._shape_timer = QTimer(self)
        self._shape_timer.setSingleShot(True)
        self._shape_timer.setInterval(250)
        self._shape_timer.timeout.connect(self._auto_refresh)
        self.grid_host.installEventFilter(self)
        self._watch = QTimer(self)
        self._watch.timeout.connect(self._refresh_tools)
        self._watch.start(500)

        if self.store.load_error:
            self.status.setText(self.store.load_error + ": lista nova será criada")
        for cam in self.store.cameras:
            self._add_tile(cam, vault.get(cam.id) or "")
        if host:
            # --host: camera avulsa (nao salva), ja selecionada e ampliada
            cam = Camera(name=host, host=host, port=port, profile=profile, path=path or "")
            tile = self._add_tile(cam, password or "", adhoc=True)
            self.expanded = tile
            self._select(tile)
        self._relayout()
        # lentes da mesma conta: so a primeira tenta o login; as irmas esperam
        # o video dela (senha errada = uma tentativa so, nao uma por lente)
        leaders = {}
        for tile in self.tiles:
            key = tile.cam.account()
            leader = leaders.get(key) if key else None
            if leader is not None and not tile.cam.auth_failed:
                self._wait_for(tile, leader)
                continue
            self._connect(tile)
            if key and tile.session.started:
                leaders.setdefault(key, tile)
        if self.selected is None and self.tiles:
            self._select(self.tiles[0])
        self._refresh_tools()

    # ----------------------------------------------------------------- barra

    def _tool(self, name, tip, slot=None):
        button = QPushButton()
        button.setObjectName("square")
        button.setIcon(icon(name))
        button.setIconSize(QSize(18, 18))
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        if slot is not None:
            button.clicked.connect(lambda _=False: slot())
        return button

    def _set_tool(self, button, name, tip, color="#E7EAF0"):
        if button.toolTip() == tip:
            return
        button.setIcon(icon(name, color))
        button.setToolTip(tip)
        button.setAccessibleName(tip)

    # ----------------------------------------------------------------- dvrip

    def _link_for(self, tile):
        link = self.links.get(tile)
        if link is None:
            password, allow_empty = self._credential(tile)
            # tipo dvrip: a porta da camera; perfil rtsp: a 34567 padrao
            port = tile.cam.port if tile.cam.profile == PROFILE_DVRIP else None
            link = self.links[tile] = DvripLink(
                tile.cam.host, tile.cam.user, password, tile.cam.label,
                port=port, allow_empty=allow_empty,
                channel=tile.cam.channel if tile.cam.profile == PROFILE_DVRIP else 0)
            link.authFailed.connect(lambda kind, t=tile: self._on_dvrip_refused(t, kind))
            if tile.cam.dvrip_failed:
                link.blocked = ("A câmera recusou o login DVRIP antes. "
                                "Edite a câmera e informe a senha de novo.")
        return link

    def _on_dvrip_refused(self, tile, kind):
        tile.cam.dvrip_failed = True
        if kind == ACCOUNT_LOCKED or tile.cam.profile == PROFILE_DVRIP:
            # conta travada, ou no tipo dvrip a mesma credencial do video:
            # o video tambem precisa parar de tentar
            tile.cam.auth_failed = True
            tile.rejected = self._credential(tile)[0]
            tile.session.stop()
            tile.set_state(AUTH_FAILED, "A câmera bloqueou a conta; aguarde antes de tentar")
            self._after_state(tile)
            self._block_siblings(tile)
        self._persist(tile)

    def _drop_link(self, tile):
        link = self.links.pop(tile, None)
        if link is not None:
            if self.ptz_panel.link is link:
                self.ptz_panel.set_link(None)
            link.close()
            self._old_links.append(link)

    def _refresh_ptz(self):
        tile = self.selected
        xm = tile is not None and tile.cam.profile in (PROFILE_RTSP, PROFILE_DVRIP)
        show = self.btn_ptz.isChecked() and xm and not self.isFullScreen()
        self.ptz_panel.setVisible(show)
        if show:
            self.ptz_panel.set_link(self._link_for(tile) if tile.kind == LIVE else None)

    def _open_records(self):
        tile = self.selected
        if tile is None or tile.kind != LIVE:
            return
        RecordsDialog(self, self._link_for(tile), tile.cam.label, self.out_dir).exec()

    # --------------------------------------------------------------- lateral

    def _toggle_sidebar(self):
        self.sidebar_open = not self.sidebar_open
        self._save_view()
        self._apply_sidebar()

    def _apply_sidebar(self):
        is_open = self.sidebar_open
        self.sidebar.setFixedWidth(SIDEBAR_OPEN if is_open else SIDEBAR_CLOSED)
        self.side_title.setVisible(is_open)
        self._refresh_version()
        self.btn_side.setText("«" if is_open else "»")
        self.btn_side.setToolTip(("Recolher" if is_open else "Expandir") + " lista (Ctrl+B)")
        self._refresh_sidebar()

    def _stored_update(self, view):
        saved = view.get("update_latest")
        if isinstance(saved, dict) and update.is_newer(saved.get("version")) \
                and update.safe_url(saved.get("url")):
            return (saved["version"], saved["url"])
        return None

    def _refresh_version(self):
        is_open = self.sidebar_open
        new = self.update_info
        if is_open:
            text = self._update_msg if self._installing else \
                f"Nova versão {new[0]} disponível" if new else (
                self._update_msg or f"YooFree {__version__}")
        else:
            text = "↑" if new else ""
        self.version_btn.setText(text)
        self.version_btn.setVisible(bool(text))
        self.version_btn.setProperty("update", bool(new))
        self.version_btn.style().unpolish(self.version_btn)
        self.version_btn.style().polish(self.version_btn)
        self.version_btn.setToolTip(
            f"Atualizar para a versão {new[0]} (você usa {__version__})" if new
            else f"Versão instalada: {__version__}. Clique para verificar atualizações")

    def _version_clicked(self):
        if self.update_info:
            bundle = update.app_bundle()
            if self._installing:
                return
            if bundle is None:
                QDesktopServices.openUrl(QUrl(self.update_info[1]))
            else:
                self._ask_install(bundle)
        elif self._update_msg != CHECKING:
            self._update_msg = CHECKING
            self._refresh_version()
            self.start_update_check(manual=True)

    def _ask_install(self, bundle):
        version = self.update_info[0]
        ok = QMessageBox.question(
            self, "Atualizar o YooFree",
            f"Baixar e instalar a versão {version}? O arquivo tem uns 60 MB e o app só "
            "reinicia depois que você confirmar de novo.")
        if ok != QMessageBox.Yes:
            return
        self._installing = True
        self._install_bundle = bundle
        self._update_msg = "Baixando 0%"
        self._refresh_version()
        threading.Thread(target=self._install_worker, args=(bundle, version),
                         daemon=True).start()

    def _install_worker(self, bundle, version):
        staging = bundle.parent / f".YooFree-update-{uuid.uuid4().hex[:8]}"
        new_app, error = "", ""
        try:
            asset = update.fetch_asset(version)
            if asset is None:
                raise update.UpdateError("o lançamento não traz o arquivo com SHA-256 para este Mac")
            url, sha256, size = asset
            shutil.rmtree(staging, ignore_errors=True)
            staging.mkdir()
            zip_path = staging / "update.zip"
            update.download(url, zip_path, sha256, size, self._install_progress.emit)
            new_app = str(update.extract_and_verify(zip_path, staging / "novo", bundle, version))
        except (update.UpdateError, OSError) as exc:
            error = str(exc) or exc.__class__.__name__
        if error:
            shutil.rmtree(staging, ignore_errors=True)
        try:
            self._install_done.emit(new_app, str(staging), error)
        except RuntimeError:
            pass  # janela ja fechada

    def _on_install_progress(self, pct):
        self._update_msg = f"Baixando {pct}%"
        self._refresh_version()

    def _on_install_done(self, new_app, staging, error):
        self._installing = False
        self._update_msg = ""
        self._refresh_version()
        if error:
            ok = QMessageBox.question(
                self, "Não consegui atualizar",
                f"{error}. Abrir a página de download para atualizar à mão?")
            if ok == QMessageBox.Yes and self.update_info:
                QDesktopServices.openUrl(QUrl(self.update_info[1]))
            return
        ok = QMessageBox.question(
            self, "Atualização pronta",
            f"A versão {self.update_info[0] if self.update_info else ''} está pronta. "
            "Reiniciar o YooFree agora? As câmeras desconectam por um instante.")
        if ok == QMessageBox.Yes:
            try:
                update.launch_swap(self._install_bundle, Path(new_app), Path(staging),
                                   self.store.dir / "update.log")
            except OSError as exc:
                shutil.rmtree(staging, ignore_errors=True)
                QMessageBox.warning(self, "Não consegui atualizar", str(exc))
                return
            self.close()
            QApplication.quit()
        else:
            shutil.rmtree(staging, ignore_errors=True)

    def _version_menu(self, pos):
        menu = QMenu(self)
        auto = menu.addAction("Verificar atualizações automaticamente")
        auto.setCheckable(True)
        auto.setChecked(self.check_updates)
        auto.triggered.connect(self._set_check_updates)
        menu.addAction("Verificar agora", lambda: self.start_update_check(manual=True))
        menu.exec(self.version_btn.mapToGlobal(pos))

    def _set_check_updates(self, on):
        self.check_updates = bool(on)
        self._save_view()

    def start_update_check(self, manual=False):
        """Consulta em thread (nunca trava a interface). Automatico: ligado e 1x por dia."""
        view = load_view(self.store.dir)
        if not manual and not (self.check_updates
                               and update.is_due(view.get("last_update_check"), time.time())):
            return
        threading.Thread(target=self._update_worker, args=(manual,), daemon=True).start()

    def _update_worker(self, manual):
        result = update.fetch_latest()
        try:
            self._update_done.emit(result, manual)
        except RuntimeError:
            pass  # janela ja fechada

    def _on_update_done(self, result, manual):
        if result is None:
            self._update_msg = "Sem conexão para verificar" if manual else ""
        else:
            try:
                data = load_view(self.store.dir)
                data["last_update_check"] = time.time()
                data["update_latest"] = {"version": result[0], "url": result[1]}
                save_view(self.store.dir, data)
            except OSError:
                pass
            self.update_info = result if update.is_newer(result[0]) else None
            self._update_msg = "Você está na versão mais recente" if manual and not self.update_info else ""
        self._refresh_version()

    def _groups(self):
        """Quadros por camera fisica (mesma conta DVRIP), na ordem da grade."""
        groups = {}
        for tile in self.tiles:
            groups.setdefault(tile.cam.account() or tile.cam.id, []).append(tile)
        return list(groups.values())

    @staticmethod
    def _primary(group):
        return min(group, key=lambda t: (t.cam.channel, t.cam.split == "bottom"))

    def _child_label(self, tile, group):
        primary = self._primary(group)
        if tile is primary:
            return "superior" if tile.cam.split == "top" else "lente 1"
        prefix = primary.cam.label + " · "
        label = tile.cam.label
        return label[len(prefix):] if label.startswith(prefix) else label

    def _refresh_sidebar(self):
        groups = self._groups()
        shape = [[t.cam.id for t in g] for g in groups]
        tree = self.cam_list
        tree.blockSignals(True)
        if shape != self._sidebar_shape:
            self._sidebar_shape = shape
            tree.clear()
            self._items = {}
            for group in groups:
                if len(group) == 1:
                    item = QTreeWidgetItem(tree)
                    item.setData(0, Qt.UserRole, group[0].cam.id)
                    self._items[group[0].cam.id] = item
                    continue
                key = self._primary(group).cam.id
                head = QTreeWidgetItem(tree)
                head.setData(0, Qt.UserRole, "grupo:" + key)
                for tile in group:
                    item = QTreeWidgetItem(head)
                    item.setData(0, Qt.UserRole, tile.cam.id)
                    self._items[tile.cam.id] = item
                head.setExpanded(key not in self.collapsed)
        tree.setIndentation(14 if self.sidebar_open else 8)
        for i, group in enumerate(groups):
            if len(group) > 1:
                head = tree.topLevelItem(i)
                name = self._primary(group).cam.label
                live = sum(t.kind == LIVE for t in group)
                head.setText(0, f"{name}\n{live}/{len(group)} ao vivo" if self.sidebar_open else "")
                head.setToolTip(0, f"{name} — {len(group)} imagens")
            for tile in group:
                item = self._items[tile.cam.id]
                state, color = BADGES.get(tile.kind, BADGES[None])
                name = tile.cam.label if len(group) == 1 else self._child_label(tile, group)
                item.setIcon(0, _dot_icon(color))
                item.setText(0, f"{name}\n{state}" if self.sidebar_open else "")
                item.setToolTip(0, f"{tile.cam.label} — {state}")
                item.setSelected(tile is self.selected)
        tree.blockSignals(False)

    def _group_toggled(self, item, collapsed):
        key = str(item.data(0, Qt.UserRole)).partition(":")[2]
        if collapsed:
            self.collapsed.add(key)
        else:
            self.collapsed.discard(key)
        self._save_view()

    def _tile_by_id(self, cam_id):
        """Aceita tambem "grupo:<id>" (cabecalho da lista)."""
        cam_id = str(cam_id).rpartition(":")[2]
        return next((t for t in self.tiles if t.cam.id == cam_id), None)

    def _list_clicked(self, item):
        tile = self._tile_by_id(item.data(0, Qt.UserRole))
        if tile is None:
            return
        self._select(tile)
        if self.expanded is not None:
            self._expand(tile)
        elif tile not in self._visible_tiles():
            self.page = self.tiles.index(tile) // self._per_page()
            self._relayout()

    def _list_double_clicked(self, item):
        if item.childCount():
            item.setExpanded(not item.isExpanded())
            return
        tile = self._tile_by_id(item.data(0, Qt.UserRole))
        if tile is not None:
            self._toggle_expand(tile)

    def _list_menu(self, pos):
        item = self.cam_list.itemAt(pos)
        if item is None:
            return
        tile = self._tile_by_id(item.data(0, Qt.UserRole))
        if tile is None:
            return
        self._select(tile)
        self._tile_menu(tile, self.cam_list.mapToGlobal(pos))

    # ----------------------------------------------------------------- ordem

    def _list_drop(self, source_id, target_id, after):
        """Dentro do grupo troca a ordem das lentes; fora dele move a camera
        inteira (as lentes vao juntas)."""
        source, target = self._tile_by_id(source_id), self._tile_by_id(target_id)
        if source is None or target is None:
            return
        groups = self._groups()
        mine = next(g for g in groups if source in g)
        theirs = next(g for g in groups if target in g)
        child = len(mine) > 1 and not str(source_id).startswith("grupo:")
        if mine is theirs:
            if not child or str(target_id).startswith("grupo:") or source is target:
                return
            members = [t for t in mine if t is not source]
            members.insert(members.index(target) + after, source)
            # so as posicoes desta camera mudam; o resto da grade fica igual
            queue = iter(members)
            self._set_order([next(queue) if t in mine else t for t in self.tiles])
        elif not child:
            groups.remove(mine)
            groups.insert(groups.index(theirs) + after, mine)
            self._set_order([t for g in groups for t in g])

    def _move_tile(self, cam_id, target):
        """Quadro solto sobre outro: assume a posicao dele."""
        tile = self._tile_by_id(cam_id)
        if tile is None or tile is target:
            return
        order = list(self.tiles)
        index = order.index(target)
        order.remove(tile)
        order.insert(index, tile)
        self._set_order(order)

    def _set_order(self, order):
        """Uma ordem so: lista lateral, grade, paginas e cameras.json."""
        if order != self.tiles:
            self.tiles = order
            try:
                self.store.reorder([t.cam.id for t in order])
            except (OSError, ValueError) as e:
                self.status.setText(f"Não consegui salvar a ordem: {e}")
            self._relayout()
        self._refresh_sidebar()

    def _drag_tile(self, tile):
        if self.expanded is not None or len(self.tiles) < 2:
            return
        mime = QMimeData()
        mime.setData(CAMERA_MIME, tile.cam.id.encode())
        drag = QDrag(tile.video)
        drag.setMimeData(mime)
        drag.setPixmap(tile.grab().scaledToWidth(180, Qt.SmoothTransformation))
        drag.exec(Qt.MoveAction)

    # ----------------------------------------------------------------- grade

    def _add_tile(self, cam, password="", adhoc=False, index=None):
        tile = CameraTile(cam, password, adhoc)
        tile.session.stateChanged.connect(lambda g, k, m, t=tile: self._on_state(t, g, k, m))
        tile.session.message.connect(lambda m, t=tile: self._on_message(t, m))
        tile.video.clicked.connect(lambda t=tile: self._select(t))
        tile.video.doubleClicked.connect(lambda t=tile: self._toggle_expand(t))
        tile.video.menuRequested.connect(lambda pos, t=tile: self._tile_menu(t, pos))
        tile.video.snapshotRequested.connect(lambda t=tile: self._snapshot(t))
        tile.video.recordRequested.connect(lambda t=tile: (self._select(t), self._toggle_rec()))
        tile.video.expandRequested.connect(lambda t=tile: self._toggle_expand(t))
        tile.video.dragRequested.connect(lambda t=tile: self._drag_tile(t))
        tile.video.cameraDropped.connect(lambda i, t=tile: self._move_tile(i, t))
        tile.firstFrame.connect(lambda img, t=tile: self._on_first_frame(t, img))
        self.tiles.insert(len(self.tiles) if index is None else index, tile)
        return tile

    def _visible_tiles(self):
        if self.expanded:
            return [self.expanded]
        per = self._per_page()
        return self.tiles[self.page * per:(self.page + 1) * per]

    def _auto_area(self):
        size = self.grid_host.size()
        if size.width() < 200 or size.height() < 120:  # ainda sem geometria
            size = self.size() * 0.8
        return size.width(), size.height()

    def _auto_layout(self):
        return auto_shape(len(self.tiles), *self._auto_area())

    def _per_page(self):
        return self._auto_layout()[2] if self.layout_n == 0 else self.layout_n

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self.grid_host and event.type() == QEvent.Resize and self.layout_n == 0:
            self._shape_timer.start()  # janela, lista lateral ou fonte da area mudou
        return super().eventFilter(obj, event)

    def _auto_refresh(self):
        cols, _, per = self._auto_layout()
        if self.layout_n == 0 and self._shape != (per, cols):
            self._relayout()

    def _page_count(self):
        return max(1, math.ceil(len(self.tiles) / self._per_page()))

    def _save_view(self):
        try:
            data = load_view(self.store.dir)  # preserva chaves de outros recursos
            data.update({"layout": self.layout_n, "sidebar_open": self.sidebar_open,
                         "collapsed": sorted(self.collapsed),
                         "quality": self.quality,
                         "check_updates": self.check_updates})
            save_view(self.store.dir, data)
        except OSError:
            pass  # preferencia de tela: perder nao quebra nada

    def _set_quality(self):
        self.quality = self.quality_box.currentData()
        self._save_view()
        self._update_streams()  # reconecta so quem muda de stream

    def _set_layout(self, n):
        self.layout_n = n
        self._save_view()
        self.expanded = None
        index = self.tiles.index(self.selected) if self.selected in self.tiles else 0
        self.page = index // self._per_page()
        self._relayout()

    def _turn_page(self, step):
        self.page = (self.page + step) % self._page_count()
        self._relayout()
        visible = self._visible_tiles()
        if visible:
            self._select(visible[0])

    def _escape(self):
        if self.isFullScreen():
            self._toggle_fullscreen()
        else:
            self._expand(None)

    def _toggle_fullscreen(self):
        full = not self.isFullScreen()
        for w in (self.sidebar, self.tools_bar, self.status):
            w.setVisible(not full)
        margin = (0, 0, 0, 0) if full else (8, 8, 8, 6)
        self.root_layout.setContentsMargins(*margin)
        if full:
            self.ptz_panel.hide()
            self.showFullScreen()
        else:
            self.showNormal()
            self._refresh_ptz()

    def _snapshot(self, tile):
        img = tile.video.image
        if img is None:
            return
        name = "YooFree_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3] + ".png"
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            ok = img.save(str(self.out_dir / name))
        except OSError:
            ok = False
        self.status.setText(f"Foto salva: {self.out_dir / name}" if ok else "Não consegui salvar a foto")

    def _relayout(self):
        while self.grid.count():
            self.grid.takeAt(0)
        self.page = min(self.page, self._page_count() - 1)
        visible = self._visible_tiles()
        n = len(visible)
        for slot in self.slots:
            slot.setParent(None)
            slot.deleteLater()
        self.slots = []
        # vagas vazias da grade viram atalho para adicionar
        if self.layout_n == 0:
            cols, _, per = self._auto_layout()
            self._shape = (per, cols)
            total = n
            cols = 1 if self.expanded is not None else cols
            rows = math.ceil(max(n, 1) / cols)
        else:
            total = self.layout_n if n and self.expanded is None else n
            cols = max(1, math.ceil(math.sqrt(total)))
            rows = math.ceil(total / cols)
        for i, tile in enumerate(visible):
            self.grid.addWidget(tile, i // cols, i % cols)
        for i in range(n, total):
            slot = QPushButton("+")
            slot.setToolTip("Adicionar câmera")
            slot.setObjectName("slot")
            slot.setMinimumSize(120, 68)
            slot.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            slot.clicked.connect(lambda _=False: self._add_camera())
            self.grid.addWidget(slot, i // cols, i % cols)
            self.slots.append(slot)
        for c in range(max(self.grid.columnCount(), self.grid.rowCount(), cols, rows)):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)
            self.grid.setRowStretch(c, 1 if c < rows else 0)
        for tile in self.tiles:
            tile.setVisible(tile in visible)
            tile.session.hidden = tile not in visible
        self.grid_host.setVisible(n > 0)
        self.empty.setVisible(n == 0)
        self.btn_back.setVisible(self.expanded is not None)
        for value, button in self.layout_buttons.items():
            button.setChecked(self.expanded is None and value == self.layout_n)
        self.pager.setVisible(self.expanded is None and self._page_count() > 1)
        self.page_label.setText(f"{self.page + 1}/{self._page_count()}")
        self._update_audio()
        self._update_streams()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._resize_timer.start()  # o stream certo depende do tamanho do quadro

    def _toggle_info(self):
        VideoWidget.show_info = not VideoWidget.show_info
        for tile in self.tiles:
            tile.video.update()

    def _toggle_expand(self, tile):
        self._expand(None if self.expanded is tile else tile)

    def _expand(self, tile):
        if tile is None and self.expanded is None:
            return
        self.expanded = tile
        if tile is not None:
            self._select(tile)
        self._relayout()

    def _small_tile(self, tile):
        """O stream leve basta? Quadro maior que ele (em pixels fisicos) pede o
        principal. Sem medida do leve, fica nele; entre os limites, mantem o
        atual (a troca reconecta, nao pode oscilar)."""
        path = tile.cam.effective_path() if tile.cam.profile != PROFILE_DVRIP else None
        sub = EXTRA if tile.cam.profile == PROFILE_DVRIP else (
            substream_path(path) if path else None)
        size = tile.sizes.get(sub)
        if size is None:
            return True
        phys = tile.video.width() * tile.video.devicePixelRatioF()
        if phys >= size[0] * SUB_UP:
            return False
        if phys <= size[0] * SUB_DOWN:
            return True
        return tile.raw_path in (None, sub)

    def _alone(self, tile):
        return self.expanded is tile or (
            self.expanded is None and self._per_page() == 1 and tile in self._visible_tiles()
        )

    def _update_audio(self):
        """No maximo uma camera toca: a que o usuario escolheu no botao de som."""
        visible = self._visible_tiles()
        for tile in self.tiles:
            tile.session.set_audible(tile is self.listening and tile in visible)
        self._refresh_sound()

    def _toggle_sound(self):
        tile = self.selected
        if tile is None or tile.cam.profile != PROFILE_DVRIP:
            return
        self.listening = None if self.listening is tile else tile
        self._update_audio()

    def _wanted_path(self, tile):
        """Caminho que a camera deve usar agora (substream so na grade).

        No tipo dvrip e o nome do stream: "Main" ou "Extra1"."""
        reduced = (not self._alone(tile) and len(self.tiles) > 1
                   and tile.cam.substream and not tile.sub_failed
                   and self.quality != "quality"
                   and (self.quality == "perf" or self._small_tile(tile)))
        if tile.cam.profile == PROFILE_DVRIP:
            return EXTRA if reduced else MAIN
        path = tile.cam.effective_path()
        if path is None:
            return None
        if reduced:
            return substream_path(path) or path
        return path

    def _update_streams(self):
        # troca substream/principal so de quem esta conectado e saudavel;
        # gravando, fica no stream atual (o SPS mudaria no meio do arquivo)
        for tile in self.tiles:
            if not tile.session.started or tile.kind in STOP_KINDS:
                continue
            if tile.session.recording:
                continue
            if self._wanted_path(tile) != tile.raw_path:
                self._connect(tile)

    # --------------------------------------------------------------- conexao

    def _connect(self, tile):
        cam = tile.cam
        tile.waiting = None
        if cam.auth_failed:
            # recusada antes (talvez em outra execucao): nao gasta outra tentativa
            tile.session.stop()
            tile.set_state(AUTH_FAILED, "A câmera recusou a senha salva; informe a senha de novo")
            self._after_state(tile)
            self._release_waiters(tile, connect=False)
            return
        password, allow_empty = self._credential(tile)
        if cam.profile in (PROFILE_RTSP, PROFILE_DVRIP) and not password and not allow_empty:
            # sem senha a camera so recusaria: espera o usuario (senha vazia
            # so com "Câmera sem senha" marcada)
            tile.session.stop()
            tile.set_state(NEED_PASSWORD, "Esta câmera exige senha")
            self._after_state(tile)
            self._release_waiters(tile, connect=False)
            return
        tile.raw_path = self._wanted_path(tile)
        path = tile.raw_path if cam.profile == PROFILE_DVRIP else fill_password(tile.raw_path, password)
        tile.session.start(
            cam.host, cam.port, path, cam.user, password, cam.profile,
            allow_empty=allow_empty, channel=cam.channel,
        )
        tile.set_state(CONNECTING, f"Conectando a {cam.host}…")
        self._after_state(tile)

    def _disconnect(self, tile, msg="Desconectado"):
        self._release_waiters(tile, connect=False)
        self._drop_link(tile)
        tile.session.stop()
        tile.video.clear()
        tile.set_state(None, msg)
        self._after_state(tile)

    def _on_state(self, tile, gen, kind, msg):
        # estado enfileirado de um cliente ja substituido (troca de stream)
        # nao pode derrubar a sessao nova
        if gen != tile.session._gen:
            return
        dvrip = tile.cam.profile == PROFILE_DVRIP
        if (kind == NOT_FOUND and not dvrip
                and tile.raw_path != tile.cam.effective_path()):
            # substream inexistente nesse firmware: segue no principal
            tile.sub_failed = True
            self._connect(tile)
            return
        if kind == LIVE and dvrip and tile.raw_path == EXTRA:
            client = tile.session.client
            if client is not None and client.stream == MAIN:
                # Extra1 recusado: o cliente ja caiu no Main sem novo login
                tile.sub_failed = True
                tile.raw_path = MAIN
        tile.set_state(kind, msg)
        if kind == AUTH_FAILED:
            tile.rejected = self._credential(tile)[0]
            tile.cam.auth_failed = True
            if dvrip:
                tile.cam.dvrip_failed = True
            self._persist(tile)
        if kind in STOP_KINDS:
            tile.session.stop()
        self._after_state(tile)
        if kind == AUTH_FAILED:
            self._block_siblings(tile)
        elif kind in STOP_KINDS:
            self._release_waiters(tile, connect=False)
        elif kind == LIVE and dvrip:
            self._release_waiters(tile, connect=True)
            self._ensure_lenses(tile)

    # --------------------------------------------------------------- lentes

    def _siblings(self, tile):
        """Outros quadros da mesma conta DVRIP (lentes da mesma camera)."""
        key = tile.cam.account()
        if key is None:
            return []
        return [t for t in self.tiles if t is not tile and t.cam.account() == key]

    def _wait_for(self, tile, leader):
        tile.session.stop()
        tile.waiting = leader
        tile.set_state(None, f"Aguardando o login de “{leader.cam.label}”")
        self._after_state(tile)

    def _release_waiters(self, leader, connect):
        for tile in [t for t in self.tiles if t.waiting is leader]:
            tile.waiting = None
            if connect:
                self._connect(tile)
            else:
                tile.set_state(None, f"“{leader.cam.label}” não conectou: conecte esta "
                                     "lente quando ela estiver ao vivo")
                self._after_state(tile)

    def _block_siblings(self, tile):
        """Senha recusada numa lente vale para todas: mesma conta, e cada
        tentativa a mais conta para o bloqueio."""
        for sib in self._siblings(tile):
            sib.waiting = None
            sib.cam.auth_failed = True
            sib.cam.dvrip_failed = True
            sib.rejected = self._credential(sib)[0]
            self._drop_link(sib)
            sib.session.stop()
            sib.set_state(AUTH_FAILED, f"A câmera recusou a senha em “{tile.cam.label}”; "
                                       "informe a senha de novo")
            self._persist(sib)
            self._after_state(sib)

    def _ensure_lenses(self, tile):
        """Camera com varios canais (ChannelNum): um quadro por lente, criado
        uma vez so (cam.lenses lembra; lente excluida nao volta)."""
        cam = tile.cam
        client = tile.session.client
        if tile.adhoc or cam.channel != 0 or cam.split == "bottom" or client is None:
            return
        total = min(getattr(client, "channels", 1), MAX_LENSES)
        if total <= max(cam.lenses, 1):
            return
        siblings = [s for s in self._siblings(tile) if not s.adhoc]
        have = {s.cam.channel for s in siblings}
        new = [Camera(name=f"{cam.label} · lente {ch + 1}", host=cam.host, port=cam.port,
                      profile=cam.profile, user=cam.user, substream=cam.substream,
                      no_password=cam.no_password, channel=ch)
               for ch in range(max(cam.lenses, 1), total) if ch not in have]
        cam.lenses = total
        last = max([tile] + siblings, key=self.tiles.index)
        if self._add_siblings(tile, new, last):
            self.status.setText(f"{cam.label}: {len(new) + 1} lentes, um quadro para cada")

    def _add_siblings(self, tile, new, after):
        """Quadros novos da conta de tile, logo depois de after. Salva tile junto."""
        cam = tile.cam
        try:
            self.store.insert_after(after.cam.id, new)
            self.store.upsert(cam)
        except (OSError, ValueError) as e:
            self.status.setText(f"Não consegui salvar a lista de câmeras: {e}")
        # mesma credencial; no cofre so se a original esta la (lembrar senha)
        if tile.password and not cam.no_password and vault.get(cam.id):
            for c in new:
                vault.set(c.id, tile.password)
        index = self.tiles.index(after) + 1
        tiles = [self._add_tile(c, tile.password, index=index + i) for i, c in enumerate(new)]
        if not tiles:
            return False
        self._relayout()
        for t in tiles:
            if tile.kind == LIVE:
                self._connect(t)
            else:
                # a grade trocou o stream da original (novo login): os novos
                # esperam ela voltar, para nao disputar sessao com o login dela
                self._wait_for(t, tile)
        return True

    # ------------------------------------------------- duas imagens num video

    def _on_first_frame(self, tile, img):
        # quadro mais alto que largo: duas lentes empilhadas num canal so
        if img.height() > img.width() and tile in self.tiles and not tile.adhoc:
            self._split(tile)

    def _twin(self, tile):
        other = {"top": "bottom", "bottom": "top"}.get(tile.cam.split)
        return next((s for s in self._siblings(tile) if other
                     and s.cam.channel == tile.cam.channel and s.cam.split == other), None)

    def _split(self, tile):
        """A original fica com a metade de cima; um quadro novo (mesma conta e
        canal) mostra a de baixo."""
        cam = tile.cam
        cam.split = "top"  # antes de salvar: falha no save nao redivide
        twin = replace(cam, id=uuid.uuid4().hex, name=f"{cam.label} · inferior", split="bottom")
        self._add_siblings(tile, [twin], tile)
        tile.refresh()

    def _join(self, tile):
        """Volta a um quadro so (fica o de cima) e nao redivide sozinho."""
        twin = self._twin(tile)
        keep, drop = (twin, tile) if twin is not None and tile.cam.split == "bottom" else (tile, twin)
        keep.cam.split = "off"
        if drop is not None:
            self._delete(drop)
        self._persist(keep)

    def _on_message(self, tile, msg):
        if tile is self.selected:
            self.status.setText(f"{tile.cam.label}: {msg}")

    def _after_state(self, tile):
        self._refresh_sidebar()
        if tile is self.selected:
            self.status.setText(f"{tile.cam.label}: {tile.msg}")
            self._refresh_tools()

    @staticmethod
    def _credential(tile):
        """(senha, allow_empty) que esta camera usa agora."""
        if tile.cam.profile == PROFILE_DVRIP and tile.cam.no_password:
            return "", True
        return tile.password, False

    def _persist(self, tile):
        if tile.adhoc:
            return
        try:
            self.store.upsert(tile.cam)
        except (OSError, ValueError) as e:
            self.status.setText(f"Não consegui salvar a lista de câmeras: {e}")

    # -------------------------------------------------------------- selecao

    def _select(self, tile):
        if self.selected is tile:
            return
        if self.selected is not None:
            self.selected.set_selected(False)
        self.selected = tile
        if tile is not None:
            tile.set_selected(True)
            self.status.setText(f"{tile.cam.label}: {tile.msg}")
        self._refresh_tools()

    def _refresh_tools(self):
        tile = self.selected
        has = tile is not None
        started = has and tile.session.started
        for b in (self.btn_conn, self.btn_edit, self.btn_rotate,
                  self.btn_zoom_in, self.btn_zoom_out):
            b.setEnabled(has)
        self._set_tool(self.btn_conn, "stop" if started else "connect",
                       "Desconectar" if started else "Conectar")
        self.btn_rec.setEnabled(has and tile.session.active)
        recording = has and tile.session.recording
        self._set_tool(self.btn_rec, "stop" if recording else "record",
                       "Parar gravação" if recording else "Gravar", "#FF6B6B")
        # PTZ e o comando proprietario da Yoosee: no perfil rtsp some
        yoosee = has and tile.cam.profile == PROFILE_YOOSEE
        self.ptz_box.setVisible(yoosee)
        for b in self.ptz_buttons.values():
            b.setEnabled(yoosee and tile.session.active)
        if has:
            self.zoom_label.setText(f"{tile.video.zoom:.1f}x")
            tile.refresh()
        self._refresh_sidebar()
        self._refresh_alert()
        # DVRIP so com o video ao vivo: ali a senha ja foi aceita pela camera
        xm = has and tile.cam.profile in (PROFILE_RTSP, PROFILE_DVRIP)
        self.btn_ptz.setVisible(xm)
        self.btn_sd.setVisible(xm)
        self.btn_sd.setEnabled(xm and tile.kind == LIVE)
        self._refresh_sound()
        self._refresh_ptz()

    def _refresh_sound(self):
        tile = self.selected
        audible = tile is not None and tile.session.audible
        self.btn_sound.setVisible(tile is not None and tile.cam.profile == PROFILE_DVRIP)
        self._set_tool(self.btn_sound, "sound" if audible else "sound_off",
                       "Silenciar (M)" if audible else "Ouvir (M)")

    def _refresh_alert(self):
        tile = self.selected
        if tile is None or tile.kind not in AUTH_KINDS:
            self.alert.hide()
            return
        if tile.kind == AUTH_FAILED:
            text = (f"A câmera “{tile.cam.label}” recusou a senha. Confira e informe de "
                    "novo (várias tentativas erradas podem bloquear a conta).")
        else:
            text = f"A câmera “{tile.cam.label}” exige senha."
        self.alert.setText(
            f"🔒 {text} <a href='senha' style='color:#FFFFFF'>Informar senha</a>"
        )
        self.alert.show()

    def _tile_menu(self, tile, pos):
        menu = QMenu(self)
        menu.addAction("Desconectar" if tile.session.started else "Conectar", self._toggle_conn)
        menu.addAction("Editar…", self._edit_selected)
        menu.addAction("Voltar à grade" if self.expanded is tile else "Ampliar",
                       lambda: self._toggle_expand(tile))
        if tile.cam.profile == PROFILE_DVRIP:
            menu.addAction("Silenciar" if tile.session.audible else "Ouvir", self._toggle_sound)
        if tile.cam.profile == PROFILE_DVRIP and not tile.adhoc:
            if tile.cam.split in ("top", "bottom"):
                menu.addAction("Juntar as duas imagens", lambda: self._join(tile))
            else:
                menu.addAction("Separar as duas imagens", lambda: self._split(tile))
        menu.addSeparator()
        menu.addAction("Excluir…", lambda: self._delete(tile, confirm=True))
        menu.exec(pos)

    # ------------------------------------------------------------- cadastro

    def _scan_network(self):
        dlg = ScanDialog(self, [t.cam.host for t in self.tiles])
        dlg.setStyleSheet(STYLE)
        if dlg.exec() != QDialog.Accepted or dlg.chosen is None:
            return
        d = dlg.chosen
        self._add_camera(Camera(name=d.name, host=d.ip, port=d.port, profile=d.profile))

    def _add_camera(self, prefill=None):
        dlg = CameraDialog(self, prefill=prefill)
        if dlg.exec() != QDialog.Accepted:
            return
        tile = self._add_tile(dlg.result_cam)
        self._apply_dialog(tile, dlg)
        self._select(tile)
        self.expanded = None
        self.page = self.tiles.index(tile) // self._per_page()
        self._relayout()
        self._connect(tile)

    def _edit_selected(self):
        tile = self.selected
        if tile is None:
            return
        alert = None
        if tile.kind == AUTH_FAILED or tile.cam.auth_failed:
            alert = "A câmera recusou a senha. Digite a senha correta."
        elif tile.kind == NEED_PASSWORD:
            alert = "Esta câmera exige senha."
        # depois de reabrir o app a senha recusada e a que veio do cofre
        rejected = tile.rejected
        if rejected is None and tile.cam.auth_failed:
            rejected = self._credential(tile)[0]
        dlg = CameraDialog(self, tile.cam, has_password=bool(tile.password),
                           alert=alert, rejected=rejected)
        code = dlg.exec()
        if code == CameraDialog.DELETE:
            self._delete(tile)
            return
        if code != QDialog.Accepted:
            return
        old = tile.cam
        siblings = self._siblings(tile)
        self._drop_link(tile)
        tile.session.stop()
        tile.cam = dlg.result_cam
        tile.session.name = tile.cam.label
        tile.sub_failed = False
        tile.adhoc = False  # salvar uma camera avulsa (--host) a torna salva
        self._apply_dialog(tile, dlg)
        new = tile.cam
        creds = (dlg.new_password is not None or new.account() != old.account()
                 or new.no_password != old.no_password)
        if creds and new.account() is not None:
            # mesma conta nas lentes: a credencial nova vale para todas, e elas
            # so tentam depois que esta for aceita
            for sib in siblings:
                self._drop_link(sib)
                sib.session.stop()
                sib.cam = replace(sib.cam, host=new.host, port=new.port, user=new.user,
                                  no_password=new.no_password, auth_failed=new.auth_failed,
                                  dvrip_failed=new.dvrip_failed)
                sib.password = tile.password
                sib.rejected = None
                sib.sub_failed = False
                self._persist(sib)
                self._save_password(sib, dlg.remember)
                self._wait_for(sib, tile)
        elif new.account() != old.account():
            self._release_waiters(tile, connect=False)  # virou outra conta
        self._relayout()
        self._connect(tile)

    def _apply_dialog(self, tile, dlg):
        if dlg.new_password is not None:
            tile.password = dlg.new_password
            tile.rejected = None
        tile.adhoc = False
        self._persist(tile)
        self._save_password(tile, dlg.remember)

    def _save_password(self, tile, remember):
        if tile.cam.no_password:
            vault.delete(tile.cam.id)
        elif remember and tile.password:
            if not vault.set(tile.cam.id, tile.password):
                self.status.setText("Cofre indisponível: a senha vale so nesta sessão")
        elif not remember:
            vault.delete(tile.cam.id)

    def _delete(self, tile, confirm=False):
        if confirm:
            ok = QMessageBox.question(
                self, "Excluir câmera",
                f"Excluir “{tile.cam.label}”? A senha salva no cofre também será apagada.",
            )
            if ok != QMessageBox.Yes:
                return
        self._release_waiters(tile, connect=False)
        self._drop_link(tile)
        tile.session.stop()
        self.tiles.remove(tile)
        if not tile.adhoc:
            try:
                self.store.remove(tile.cam.id)
            except OSError as e:
                self.status.setText(f"Não consegui salvar a lista de câmeras: {e}")
        vault.delete(tile.cam.id)
        self._deleted = getattr(self, "_deleted", [])
        self._deleted.append(tile.session)  # threads ainda podem estar saindo
        if self.expanded is tile:
            self.expanded = None
        if self.listening is tile:
            self.listening = None
        if self.selected is tile:
            self.selected = None
            if self.tiles:
                self._select(self.tiles[0])
        tile.setParent(None)
        tile.hide()
        self._relayout()
        self._refresh_tools()

    # ------------------------------------------------------------------ acoes

    def _toggle_conn(self):
        tile = self.selected
        if tile is None:
            return
        if tile.session.started:
            self._disconnect(tile)
            return
        if tile.cam.auth_failed or tile.kind in AUTH_KINDS:
            self._edit_selected()  # repetir a mesma senha nao adianta
            return
        self._connect(tile)

    def _ptz(self, cmd):
        if self.selected is not None:
            self.selected.session.ptz(cmd)

    def _toggle_rec(self):
        tile = self.selected
        if tile is None:
            return
        self.status.setText(f"{tile.cam.label}: " + tile.session.toggle_recording(self.out_dir))
        self._refresh_tools()

    def _rotate(self):
        if self.selected is None:
            return
        video = self.selected.video
        video.rotation = (video.rotation + 90) % 360
        video.update()

    def _zoom(self, delta):
        if self.selected is None:
            return
        video = self.selected.video
        video.zoom = min(MAX_ZOOM, max(MIN_ZOOM, video.zoom + delta))
        self.zoom_label.setText(f"{video.zoom:.1f}x")
        video.update()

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
        self._ptz("ZOOM_IN" if zoom_in else "ZOOM_OUT")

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
            self._ptz("ZOOM_STOP")
            self._zoom_held = None

    def _ptz_repeat(self, cmd):
        # autoRepeat so quando o botao continua pressionado; o click do
        # release (ja solto) nao repete.
        b = self.ptz_buttons.get(cmd)
        if b is not None and b.isDown():
            self._ptz(cmd)

    # ------------------------------------------------------------ encerramento

    def shutdown(self, timeout=3.0):
        """Para todas as cameras e espera as threads (prazo unico p/ todas)."""
        self._watch.stop()
        sessions = [t.session for t in self.tiles] + getattr(self, "_deleted", [])
        for s in sessions:
            s.stop()
        for tile in list(self.links):
            self._drop_link(tile)
        deadline = time.time() + timeout
        joined = all([s.join(deadline) for s in sessions])
        for link in self._old_links:
            link.join(max(deadline - time.time(), 0))
        return joined

    def closeEvent(self, event):  # noqa: N802
        self.shutdown()
        super().closeEvent(event)


def window_icon():
    """Icone do app (tambem usado pelo atalho do sistema)."""
    path = str(Path(__file__).with_name("icon.png"))
    if sys.platform != "darwin":
        return QIcon(path)
    # o Dock espera ~10% de margem; sem ela o icone fica maior que os vizinhos
    canvas = QPixmap(512, 512)
    canvas.fill(Qt.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    painter.drawPixmap(QRect(50, 50, 412, 412), QPixmap(path))
    painter.end()
    return QIcon(canvas)


def run(host=None, password="", profile=PROFILE_YOOSEE, path=None, port=None):
    if port is None:
        port = DVRIP_PORT if profile == PROFILE_DVRIP else 554
    app = QApplication([])
    # antes de qualquer QStandardPaths: define a pasta de config do app
    app.setApplicationName("YooFree")
    app.setWindowIcon(window_icon())
    win = MainWindow(host, password, profile, path, port)
    win.show()
    win.start_update_check()
    app.exec()
