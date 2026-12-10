"""Escolhe o backend de video disponivel.

- Linux com GStreamer: usa GStreamer (mais leve, aproveita plugins do sistema)
- Windows / sem GStreamer: usa PyAV (FFmpeg empacotado, pip)

Forca um backend com a variavel de ambiente YOOFREE_PLAYER=av|gst.
"""

import collections
import os
import threading


def create_player():
    choice = os.environ.get("YOOFREE_PLAYER", "").lower()

    if choice == "av":
        from .player_av import VideoPlayer
        return VideoPlayer()

    if choice != "gst":
        try:
            from .player_gst import VideoPlayer
            return VideoPlayer()
        except Exception:  # noqa: BLE001  (sem gi/GStreamer -> cai pro PyAV)
            pass

    from .player_av import VideoPlayer
    return VideoPlayer()


class DecodeWorker:
    """Fila limitada entre a thread RTSP e o player (uma por camera).

    A decodificacao (e o to_ndarray do PyAV) sai da thread da UI. Se o decoder
    atrasar e a fila encher, em vez de acumular latencia ela e esvaziada e tudo
    e descartado ate o proximo keyframe (sem keyframe o decoder so produziria
    lixo). O player so recebe dados depois de set_ready(): o start() dele roda
    na thread da UI (o GStreamer cria um QTimer), quando o codec e conhecido.
    """

    MAX_QUEUE = 12  # ~0,5 s a 25 fps

    def __init__(self, player, name="cam"):
        self._player = player
        self._q = collections.deque()
        self._cv = threading.Condition()
        self._ready = False
        self._stopping = False
        self._wait_key = True  # comeca num keyframe
        self.dropped = 0
        self._thread = threading.Thread(target=self._run, name=f"decode-{name}", daemon=True)
        self._thread.start()

    def set_ready(self):
        with self._cv:
            self._ready = True
            self._cv.notify()

    def put(self, annexb, pts_us, key):
        """Chamado na thread RTSP; nunca bloqueia."""
        with self._cv:
            if self._stopping:
                return
            if self._wait_key and not key:
                self.dropped += 1
                return
            if len(self._q) >= self.MAX_QUEUE:
                self.dropped += len(self._q)
                self._q.clear()
                if not key:
                    self._wait_key = True
                    self.dropped += 1
                    return
            self._wait_key = False
            self._q.append((annexb, pts_us))
            self._cv.notify()

    def stop(self, timeout=2.0):
        """Para e espera a thread (no maximo um decode em andamento)."""
        with self._cv:
            self._stopping = True
            self._q.clear()
            self._cv.notify()
        self._thread.join(timeout)

    @property
    def alive(self):
        return self._thread.is_alive()

    def _run(self):
        while True:
            with self._cv:
                while not self._stopping and not (self._ready and self._q):
                    self._cv.wait()
                if self._stopping:
                    return
                annexb, pts = self._q.popleft()
            self._player.push(annexb, pts)
