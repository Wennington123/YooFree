"""Janela "Procurar câmeras na rede"."""

import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from . import discovery

_TYPES = {"dvrip": "XMEye / iCSee", "rtsp": "RTSP", "yoosee": "Yoosee (provável)"}


class ScanDialog(QDialog):
    """Varre a rede numa thread; devolve em .chosen a camera escolhida."""

    _progress = Signal(int, int)
    _finished = Signal(list)

    def __init__(self, parent, saved_hosts, scan=discovery.scan):
        super().__init__(parent)
        self.setWindowTitle("Procurar câmeras na rede")
        self.resize(620, 420)
        self.chosen = None
        self._saved = set(saved_hosts)
        self._scan = scan
        self._cancel = threading.Event()

        self.message = QLabel()
        self.message.setObjectName("muted")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _: self._add())
        self.list.currentRowChanged.connect(lambda _: self._refresh_add())

        buttons = QFrame()
        buttons.setObjectName("bar")
        row = QHBoxLayout(buttons)
        self.btn_again = QPushButton("Procurar de novo")
        self.btn_again.setAutoDefault(False)
        self.btn_again.clicked.connect(self.start)
        close = QPushButton("Fechar")
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        self.btn_add = QPushButton("Adicionar")
        self.btn_add.setObjectName("primary")
        self.btn_add.setDefault(True)
        self.btn_add.clicked.connect(self._add)
        row.addWidget(self.btn_again)
        row.addStretch(1)
        row.addWidget(close)
        row.addWidget(self.btn_add)

        layout = QVBoxLayout(self)
        layout.addWidget(self.message)
        layout.addWidget(self.bar)
        layout.addWidget(self.list, 1)
        layout.addWidget(buttons)

        self._progress.connect(self._on_progress)
        self._finished.connect(self._fill)
        self.start()

    def start(self):
        self.list.clear()
        self.btn_again.setEnabled(False)
        self.btn_add.setEnabled(False)
        self.bar.setValue(0)
        self.bar.show()
        self.message.setText("Procurando câmeras na sua rede…")
        threading.Thread(target=self._run, name="scan", daemon=True).start()

    def _run(self):
        try:
            found = self._scan(on_progress=self._emit_progress, cancelled=self._cancel.is_set)
        except OSError:
            found = []
        if not self._cancel.is_set():
            self._finished.emit(found)

    def _emit_progress(self, done, total):
        if not self._cancel.is_set():
            self._progress.emit(done, total)

    def _on_progress(self, done, total):
        self.bar.setMaximum(total)
        self.bar.setValue(done)

    def _fill(self, devices):
        self.bar.hide()
        self.btn_again.setEnabled(True)
        for d in devices:
            saved = d.ip in self._saved
            title = f"{d.ip}   {d.name}".rstrip() + ("   ✓ já adicionada" if saved else "")
            kind = ("O-KAM / VeePai (provável)"
                    if d.profile == "yoosee" and d.port in (10554, 10555)
                    else _TYPES[d.profile])
            details = [kind, f"porta {d.port}"]
            if d.mac:
                details.append(d.mac)
            if d.serial:
                details.append(f"SN {d.serial}")
            item = QListWidgetItem(title + "\n" + " · ".join(details))
            item.setData(Qt.UserRole, d)
            if saved:
                item.setFlags(Qt.NoItemFlags)
            self.list.addItem(item)
        new = [i for i in range(self.list.count()) if self.list.item(i).flags() & Qt.ItemIsEnabled]
        if new:
            self.list.setCurrentRow(new[0])
        self._refresh_add()
        self.message.setText(
            f"{len(devices)} encontradas, {len(new)} novas" if devices
            else "Nenhuma câmera encontrada. Confira se o computador está na mesma rede."
        )

    def _refresh_add(self):
        item = self.list.currentItem()
        self.btn_add.setEnabled(bool(item and item.flags() & Qt.ItemIsEnabled))

    def _add(self):
        item = self.list.currentItem()
        if item and item.flags() & Qt.ItemIsEnabled:
            self.chosen = item.data(Qt.UserRole)
            self.accept()

    def done(self, code):
        self._cancel.set()
        super().done(code)
