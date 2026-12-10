"""Painel PTZ e gravacoes do cartao SD (protocolo DVRIP, porta 34567)."""

import queue
import threading

from PySide6.QtCore import QDate, QObject, Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDateEdit,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
)

from .dvrip import DVRIP_AUTH_KINDS, DvripError, DvripSession
from .dvrip_ptz import DvripPtz
from .dvrip_records import DOWNLOAD, PLAY, Playback, list_day
from .hevc import HevcDepacketizer
from .player import DecodeWorker, create_player

PORT = 34567

_TIPS = {
    "UP": "Mover para cima", "DOWN": "Mover para baixo",
    "LEFT": "Mover para a esquerda", "RIGHT": "Mover para a direita",
    "UP_LEFT": "Mover para cima e esquerda", "UP_RIGHT": "Mover para cima e direita",
    "DOWN_LEFT": "Mover para baixo e esquerda", "DOWN_RIGHT": "Mover para baixo e direita",
    "ZOOM_IN": "Aproximar", "ZOOM_OUT": "Afastar",
    "FOCUS_NEAR": "Focar perto", "FOCUS_FAR": "Focar longe",
    "IRIS_OPEN": "Abrir íris (mais claro)", "IRIS_CLOSE": "Fechar íris (mais escuro)",
}


class DvripLink(QObject):
    """Sessao DVRIP de uma camera numa thread propria, com comandos em fila.

    O login so acontece no primeiro comando pedido pelo usuario. Senha recusada
    bloqueia o link: a conta admin e a mesma do video e pode ser travada.
    """

    status = Signal(str)
    authFailed = Signal(str)
    _done = Signal(object, object)

    def __init__(self, host, user, password, name="", port=PORT, allow_empty=False, channel=0):
        super().__init__()
        self._args = (host, password, user, port or PORT, name)
        self._allow_empty = allow_empty
        self.channel = channel  # lente da camera multi-lente (PTZ e gravacoes)
        self.blocked = None
        self.session = None
        self._ptz = None
        self._queue = queue.Queue()
        self._done.connect(self._deliver)
        self._thread = threading.Thread(target=self._run, name=f"dvrip-ui-{name}", daemon=True)
        self._thread.start()

    def run(self, job, on_ok=None):
        """job(session, ptz) roda na thread do link; on_ok(resultado) na UI."""
        if self.blocked:
            self.status.emit(self.blocked)
            return
        self._queue.put((job, on_ok))

    def close(self):
        self._queue.put(None)

    def join(self, timeout):
        self._thread.join(timeout)

    def _deliver(self, callback, result):
        callback(result)

    def _connect(self):
        if self.session is not None and self.session.logged_in:
            return
        host, password, user, port, name = self._args
        self.status.emit(f"Conectando (porta {port})…")
        session = DvripSession(host, password, user=user, port=port, name=name,
                               allow_empty=self._allow_empty)
        session.login()
        self.session = session
        self._ptz = DvripPtz(session, channel=self.channel)

    def _run(self):
        while True:
            item = self._queue.get()
            if item is None:
                break
            job, on_ok = item
            if self.blocked:
                continue
            try:
                self._connect()
                result = job(self.session, self._ptz)
                self.status.emit("")
                if on_ok is not None:
                    self._done.emit(on_ok, result)
            except DvripError as e:
                if e.kind in DVRIP_AUTH_KINDS:
                    self.blocked = f"{e}. Não vou tentar de novo."
                    self.authFailed.emit(e.kind)
                self.status.emit(self.blocked or str(e))
            except (OSError, ValueError) as e:
                self.status.emit(f"Falha: {e}")
        if self.session is not None:
            self.session.logout()


class PtzPanel(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("bar")
        self.setFixedWidth(190)
        self.link = None
        layout = QVBoxLayout(self)
        title = QLabel("PTZ")
        title.setObjectName("title")
        layout.addWidget(title)

        pad = QGridLayout()
        pad.setSpacing(4)
        arrows = (("↖", "UP_LEFT"), ("↑", "UP"), ("↗", "UP_RIGHT"),
                  ("←", "LEFT"), None, ("→", "RIGHT"),
                  ("↙", "DOWN_LEFT"), ("↓", "DOWN"), ("↘", "DOWN_RIGHT"))
        self.buttons = {}
        for i, item in enumerate(arrows):
            if item:
                pad.addWidget(self._hold(*item), i // 3, i % 3, Qt.AlignCenter)
        layout.addLayout(pad)

        speed_row = QHBoxLayout()
        speed_row.addWidget(QLabel("Velocidade"))
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(1, 8)
        self.speed.setValue(4)
        speed_row.addWidget(self.speed)
        layout.addLayout(speed_row)

        for label, minus, plus in (("Zoom", "ZOOM_OUT", "ZOOM_IN"),
                                   ("Foco", "FOCUS_NEAR", "FOCUS_FAR"),
                                   ("Íris", "IRIS_CLOSE", "IRIS_OPEN")):
            row = QHBoxLayout()
            row.addWidget(self._hold("−", minus))
            text = QLabel(label)
            text.setAlignment(Qt.AlignCenter)
            row.addWidget(text, 1)
            row.addWidget(self._hold("+", plus))
            layout.addLayout(row)

        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Preset"))
        self.preset = QSpinBox()
        self.preset.setRange(1, 255)
        preset_row.addWidget(self.preset, 1)
        layout.addLayout(preset_row)
        for label, method in (("Ir", "goto_preset"), ("Salvar posição", "set_preset"),
                              ("Apagar", "clear_preset")):
            b = QPushButton(label)
            b.setToolTip({"goto_preset": "Mover para a posição salva neste número",
                          "set_preset": "Guardar a posição atual neste número",
                          "clear_preset": "Apagar a posição salva neste número"}[method])
            b.clicked.connect(lambda _=False, m=method: self._preset(m))
            layout.addWidget(b)

        self.message = QLabel()
        self.message.setObjectName("muted")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        layout.addStretch(1)
        self.message.setText("Conecte a câmera para mover.")
        self.setEnabled(False)

    def _hold(self, label, action):
        b = QPushButton(label)
        b.setObjectName("square")
        b.setToolTip(_TIPS[action])
        b.pressed.connect(lambda: self._move(action))
        b.released.connect(self._halt)
        self.buttons[action] = b
        return b

    def set_link(self, link):
        if link is self.link:
            return
        if self.link is not None:
            self.link.status.disconnect(self.message.setText)
        self.link = link
        self.message.setText((link.blocked or "") if link else "Conecte a câmera para mover.")
        if link is not None:
            link.status.connect(self.message.setText)
        self.setEnabled(link is not None)

    def _move(self, action):
        if self.link:
            speed = self.speed.value()
            self._moving = self.link
            self.link.run(lambda s, ptz: ptz.start(action.lower(), speed))

    def _halt(self):
        # para na camera que recebeu o inicio, mesmo se a selecao mudou
        link = getattr(self, "_moving", None)
        if link:
            link.run(lambda s, ptz: ptz.stop())

    def _preset(self, method):
        if self.link:
            number = self.preset.value()
            self.link.run(lambda s, ptz: getattr(ptz, method)(number))


class RecordsDialog(QDialog):
    """Lista as gravacoes do SD por dia, reproduz e baixa."""

    _codec = Signal(int, str)
    _info = Signal(int, str)
    _frame = Signal(QImage)

    def __init__(self, parent, link, title, out_dir):
        super().__init__(parent)
        self.setWindowTitle(f"Gravações — {title}")
        self.resize(900, 520)
        self.link = link
        self.out_dir = out_dir
        self.records = []
        self.playback = None
        self.worker = None
        self._gen = 0
        self.player = create_player()
        self.player.frameReady.connect(self._frame)
        self._frame.connect(self._show_frame)
        self._codec.connect(self._on_codec)
        self._info.connect(self._on_info)

        bar = QFrame()
        bar.setObjectName("bar")
        top = QHBoxLayout(bar)
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd/MM/yyyy")
        self.btn_search = QPushButton("Buscar")
        self.btn_search.setObjectName("primary")
        self.btn_search.clicked.connect(self.search)
        self.btn_play = QPushButton("Reproduzir")
        self.btn_play.clicked.connect(lambda: self._start(PLAY))
        self.btn_download = QPushButton("Baixar")
        self.btn_download.clicked.connect(lambda: self._start(DOWNLOAD))
        self.btn_stop = QPushButton("Parar")
        self.btn_stop.clicked.connect(self.stop)
        top.addWidget(self.date)
        top.addWidget(self.btn_search)
        top.addStretch(1)
        top.addWidget(self.btn_play)
        top.addWidget(self.btn_download)
        top.addWidget(self.btn_stop)

        self.list = QListWidget()
        self.list.setFixedWidth(240)
        self.list.itemDoubleClicked.connect(lambda _: self._start(PLAY))
        self.screen = QLabel("Escolha um dia e clique em Buscar")
        self.screen.setAlignment(Qt.AlignCenter)
        self.screen.setMinimumSize(480, 270)
        self.screen.setStyleSheet("background:#000;color:#566072;")
        body = QHBoxLayout()
        body.addWidget(self.list)
        body.addWidget(self.screen, 1)

        self.message = QLabel()
        self.message.setObjectName("status")
        self.message.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(bar)
        layout.addLayout(body, 1)
        layout.addWidget(self.message)
        link.status.connect(self.message.setText)

    def search(self):
        day = self.date.date().toPython()
        self.list.clear()
        self.records = []
        channel = self.link.channel
        self.link.run(lambda s, ptz: list_day(s, day, channel=channel), self._fill)

    def _fill(self, records):
        self.records = records
        self.list.clear()
        for r in records:
            size = ""
            if r.size_kb:
                size = f"  {r.size_kb} KB" if r.size_kb < 1024 else f"  {r.size_kb / 1024:.0f} MB"
            self.list.addItem(f"{r.begin:%H:%M:%S} – {r.end:%H:%M:%S}{size}")
        self.message.setText(f"{len(records)} gravações" if records else "Nenhuma gravação nesse dia")

    def _start(self, mode):
        row = self.list.currentRow()
        if not 0 <= row < len(self.records):
            self.message.setText("Selecione uma gravação na lista")
            return
        record = self.records[row]
        self.stop()
        gen = self._gen
        worker = None
        if mode == PLAY:
            worker = self.worker = DecodeWorker(self.player, "sd")
        else:
            try:
                self.out_dir.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                self.message.setText(f"Não consegui criar a pasta: {e.strerror or e}")
                return
        save_dir = str(self.out_dir) if mode == DOWNLOAD else None

        def job(session, ptz):
            if gen != self._gen:
                return None
            holder = []

            def on_au(nals, pts):
                if worker is not None and gen == self._gen:
                    worker.put(HevcDepacketizer.annexb(nals), pts, holder[0].is_keyframe(nals))

            def on_state(kind, msg):
                saved = holder[0].saved_path
                self._info.emit(gen, f"Salvo em {saved}" if saved else msg)

            def on_progress(done, total):
                if mode == DOWNLOAD:
                    self._info.emit(gen, f"Baixando… {done / 1048576:.1f} MB")

            holder.append(Playback(
                session, record, mode=mode, save_dir=save_dir,
                on_codec=lambda codec: self._codec.emit(gen, codec),
                on_access_unit=on_au, on_state=on_state, on_progress=on_progress,
            ))
            holder[0].start()
            return holder[0]

        def started(playback):
            if playback is None:
                return
            if gen != self._gen:
                playback.stop()
            else:
                self.playback = playback

        self.link.run(job, started)

    def _on_codec(self, gen, codec):
        if gen != self._gen or self.worker is None:
            return
        self.player.start(codec)
        self.worker.set_ready()

    def _on_info(self, gen, text):
        if gen == self._gen:
            self.message.setText(text)

    def _show_frame(self, img):
        if self.worker is not None:
            self.screen.setPixmap(QPixmap.fromImage(img).scaled(
                self.screen.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def stop(self):
        self._gen += 1
        if self.playback is not None:
            self.playback.stop()
            self.playback = None
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
            self.player.stop()

    def done(self, code):
        self.stop()
        self.link.status.disconnect(self.message.setText)
        super().done(code)
