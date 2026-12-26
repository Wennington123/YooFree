"""Audio das cameras: G.711 A-law para PCM 16-bit e saida pelo QtMultimedia."""

import os
import struct
import sys
import time

from PySide6.QtCore import QObject

BUFFER_MS = 400      # teto do atraso: o que nao couber e descartado
PREBUFFER_MS = 120   # junta isto antes de tocar, senao o jitter da rede vira estalo
RETRY_SECS = 5
_SINK_OK = ("NoError", "UnderrunError")


def _alaw_sample(value):
    a = value ^ 0x55
    t = (a & 0x0F) << 4
    seg = (a & 0x70) >> 4
    t += 8 if seg == 0 else 0x108
    if seg > 1:
        t <<= seg - 1
    return t if a & 0x80 else -t


_ALAW = [struct.pack("=h", _alaw_sample(v)) for v in range(256)]


def alaw_to_pcm16(payload):
    """PCM 16-bit mono na ordem de bytes da maquina (a que o QAudioFormat usa)."""
    return b"".join([_ALAW[b] for b in payload])


def _bytes_for(ms, rate):
    return rate * ms // 1000 * 2


def import_multimedia():
    # o plugin padrao traria um segundo FFmpeg ao processo, ao lado do do PyAV
    if sys.platform == "darwin":
        os.environ.setdefault("QT_MEDIA_BACKEND", "darwin")
    from PySide6 import QtMultimedia  # noqa: PLC0415

    return QtMultimedia


def open_sink(rate):
    """(sink, device) tocando na saida padrao, ou None se nao ha como tocar."""
    qtm = import_multimedia()
    output = qtm.QMediaDevices.defaultAudioOutput()
    if output.isNull():
        return None
    fmt = qtm.QAudioFormat()
    fmt.setSampleRate(rate)
    fmt.setChannelCount(1)
    fmt.setSampleFormat(qtm.QAudioFormat.SampleFormat.Int16)
    sink = qtm.QAudioSink(output, fmt)
    sink.setBufferSize(_bytes_for(BUFFER_MS, rate))
    device = sink.start()
    if device is None or sink.error().name not in _SINK_OK:
        return None
    return sink, device


class AudioPlayer(QObject):
    """Toca PCM mono. Vive na thread da UI: feed() e stop() so podem vir dela."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sink = None
        self._device = None
        self._rate = 0
        self._pending = bytearray()
        self._retry_at = 0.0
        self._devices = None

    def feed(self, pcm, rate):
        if self._sink is not None and (rate != self._rate or self._failed()):
            self.stop()
        if self._sink is None and not self._open(rate):
            return
        self._pending += pcm
        prebuffer = _bytes_for(PREBUFFER_MS, rate)
        free = self._sink.bytesFree()
        ran_dry = free >= self._sink.bufferSize()
        if ran_dry and len(self._pending) < prebuffer:
            return
        size = min(free, len(self._pending)) & ~1
        if size > 0:
            self._device.write(bytes(self._pending[:size]))
            del self._pending[:size]
        excess = len(self._pending) - prebuffer
        if excess > 0:
            del self._pending[:excess]

    def stop(self):
        sink, self._sink, self._device = self._sink, None, None
        self._pending.clear()
        if sink is not None:
            sink.stop()
            sink.deleteLater()

    def _failed(self):
        return (self._sink.error().name not in _SINK_OK
                or self._sink.state().name == "StoppedState")

    def _open(self, rate):
        now = time.monotonic()
        if now < self._retry_at:
            return False
        try:
            opened = open_sink(rate)
            self._watch_devices()
        except (ImportError, OSError, RuntimeError):
            opened = None  # ex.: Linux sem libpulse
        if opened is None:
            self._retry_at = now + RETRY_SECS
            return False
        self._sink, self._device = opened
        self._rate = rate
        return True

    def _watch_devices(self):
        if self._devices is None:
            self._devices = import_multimedia().QMediaDevices(self)
            self._devices.audioOutputsChanged.connect(self._on_outputs_changed)

    def _on_outputs_changed(self):
        # fone conectado ou removido: o proximo pacote reabre na saida padrao
        self._retry_at = 0.0
        self.stop()
