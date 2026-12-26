"""Video ao vivo pela porta DVRIP (34567), como o iCSee/VMS.

Mesma interface que a CameraSession usa do RtspClient: start/stop/join/alive,
on_access_unit(nals, pts_us), on_state(kind, msg) com os estados de rtsp.py,
on_codec(codec), is_keyframe, codec, send_ptz (no-op: PTZ vai pelo painel
DVRIP de ui_dvrip.py).

Fluxo 4.8.1 do protocolo (igual a reproducao de dvrip_records.py): login no
socket principal, socket de dados novo com claim OPMonitor (1413) que leva so
o SessionID, OPMonitor Start (1410) pelo socket principal e quadros (1412) no
socket de dados. O socket principal fica com o keepalive da sessao.
StreamType "Main" (cheio) ou "Extra1" (reduzido, na grade); Extra1 recusado
ou sem video cai no Main sem novo login.

Conta (mesma regra de rtsp.py/dvrip.py): uma DvripSession por tentativa.
- recusa da credencial (AUTH_FAILED/USER_NOT_FOUND/ACCOUNT_LOCKED) para e
  sobe AUTH_FAILED: a UI marca cam.auth_failed;
- resposta incerta no login (AUTH_UNKNOWN) com a credencial ainda nao
  comprovada nesta instancia para (FATAL); ja comprovada, reconecta;
- reconexao com backoff so para erro de rede depois de um login aceito, ou
  quando o login nem foi enviado (porta fechada, outro login em curso);
- senha vazia so com allow_empty (caixa "Câmera sem senha" marcada).
Nenhuma mensagem leva senha, hash ou dado cru da camera.

Corpo do OPMonitor portado de OpenIPC/python-dvr (start_monitor), licenca
MIT, Copyright (c) 2017 Eliot Kent Woodrich (texto completo no topo de
dvrip.py).
"""

from __future__ import annotations

import socket
import threading
import time

from .dvrip import (
    ALREADY_LOGGED_IN,
    AUTH_UNKNOWN,
    DEFAULT_PORT,
    DVRIP_AUTH_KINDS,
    HEAD_FLAG,
    HEADER,
    LOGIN_BUSY,
    MAX_JSON,
    MESSAGES,
    MSG_MONITOR,
    MSG_MONITOR_CLAIM,
    MSG_KEEPALIVE,
    MSG_MONITOR_DATA,
    OFFLINE,
    REPLY_TIMEOUT,
    RET_BUSY,
    RET_OK,
    DvripError,
    DvripSession,
    close_socket,
    decode_json,
    net_reason,
    pack_packet,
    read_packet,
    reply_ret,
    ret_text,
)
from .dvrip_records import MAX_MEDIA_PACKET, AudioFrame, FrameParser
from .h264 import H264Depacketizer
from .hevc import HevcDepacketizer
from .rtsp import AUTH_FAILED, CONNECTING, FATAL, LIVE, NEED_PASSWORD, RECONNECTING

MODE_MAIN = "main"   # python-dvr: claim, start e midia no socket autenticado
MODE_DATA = "data"   # documento 4.8.1: socket de dados com claim
MAIN = "Main"
EXTRA = "Extra1"
STREAMS = (MAIN, EXTRA)


class _Fatal(Exception):
    def __init__(self, kind, msg):
        super().__init__(msg)
        self.kind = kind


class _Retry(Exception):
    pass


class _Refused(Exception):
    """A camera recusou o stream pedido (claim/start)."""


def _refused(ret):
    if ret in RET_BUSY:
        # limite de sessoes: nao e a senha; FATAL sem laco de login
        return _Refused(MESSAGES[ALREADY_LOGGED_IN])
    return _Refused(f"Vídeo ao vivo recusado ({ret_text(ret)})")


class _Reader:
    """Pacotes DVRIP de um socket com timeout curto sem perder alinhamento."""

    def __init__(self, sock):
        self.sock = sock
        self.buf = bytearray()
        self._held = None

    def next(self):
        pkt = self.peek()
        if pkt is not None:
            self.drop()
        return pkt

    def drop(self):
        self._held = None

    def peek(self):
        """Pacote (msgid, data) ou None se o recv expirou. ConnectionError se fechou."""
        if self._held is not None:
            return self._held
        while True:
            if len(self.buf) >= HEADER.size:
                head, _v, _a, _b, _sid, _seq, _ch, _end, msgid, length = HEADER.unpack_from(self.buf)
                if head != HEAD_FLAG or length > MAX_MEDIA_PACKET:
                    raise ConnectionError("fluxo DVRIP inválido")
                total = HEADER.size + length
                if len(self.buf) >= total:
                    data = bytes(self.buf[HEADER.size:total])
                    del self.buf[:total]
                    self._held = (msgid, data)
                    return self._held
            try:
                chunk = self.sock.recv(262144)
            except socket.timeout:
                return None
            if not chunk:
                raise ConnectionError("a câmera fechou o vídeo")
            self.buf += chunk


class DvripLiveClient:
    STALL_SECS = 10      # sem quadro por esse tempo = video parado, reconecta
    MAX_BACKOFF = 30
    STOP_TIMEOUT = 1.5
    CLAIM_TIMEOUT = REPLY_TIMEOUT
    START_WAIT = 2.0     # espera pela resposta do Start no socket principal
    LIVE_RESET = 30      # ao vivo por esse tempo zera o backoff

    def __init__(self, host, port=DEFAULT_PORT, stream=MAIN, password="", user="admin",
                 allow_empty=False, on_access_unit=None, on_state=None, on_codec=None,
                 name="", channel=0, on_audio_frame=None):
        self.host = str(host)
        self.port = int(port or DEFAULT_PORT)
        self.stream = stream if stream in STREAMS else MAIN
        self.user = user or "admin"
        self.name = name or self.host
        self.channel = int(channel)
        self.channels = 1          # ChannelNum do ultimo login aceito
        self.on_access_unit = on_access_unit or (lambda nals, pts_us: None)
        self.on_state = on_state or (lambda kind, msg: None)
        self.on_codec = on_codec or (lambda codec: None)
        # (payload G.711 A-law, taxa em Hz), na thread deste cliente
        self.on_audio_frame = on_audio_frame or (lambda payload, sample_rate: None)
        self.codec = None
        self.state = None
        self._password = password or ""
        self._allow_empty = bool(allow_empty)
        self._running = False
        self._wake = threading.Event()
        self._thread = None
        self._sock = None          # socket da midia (o de dados ou o principal)
        self._reader = None
        self._session = None
        self._opened = None        # (modo, stream) com Start aceito (para o Stop)
        self._mode = MODE_MAIN     # socket principal primeiro (python-dvr)
        self._mode_ok = False      # o modo atual ja entregou video
        self._proven = False       # login aceito por esta instancia
        self._after_busy = False   # esperou o login de outra instancia
        self._extra_ok = False     # o Extra1 ja entregou video
        self._live = False
        self._live_since = 0.0
        self._t0 = None
        self._last_pts = -1

    # ------------------------------------------------------------ publico

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, name=f"dvrip-live-{self.name}", daemon=True)
        self._thread.start()

    def stop(self):
        """Pede a parada sem bloquear. Nao fecha o socket da sessao no meio
        do login (viraria resposta incerta causada por nos)."""
        self._running = False
        self._wake.set()
        sock = self._sock
        # socket de dados: fecha para acordar o recv. O principal (modo
        # python-dvr) nao: o leitor ve o stop em ate 1 s e manda o Stop
        if sock is not None and self._opened_mode() != MODE_MAIN:
            close_socket(sock)

    def _opened_mode(self):
        opened = self._opened
        return opened[0] if opened else None

    def join(self, timeout=None):
        if self._thread is not None:
            self._thread.join(timeout)

    @property
    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def is_keyframe(self, nals):
        if self.codec == "h264":
            return H264Depacketizer.is_keyframe(nals)
        return HevcDepacketizer.is_keyframe(nals)

    def send_ptz(self, command):
        return  # PTZ do tipo dvrip vai pelo painel (DvripPtz)

    # ------------------------------------------------------------ interno

    def _emit(self, kind, msg):
        if self._running:
            self.state = kind
            self.on_state(kind, msg)

    def _run(self):
        attempt = 0
        while self._running:
            self._live = False
            reason = "Conexão DVRIP caiu"
            try:
                self._attempt()
                if not self._running:
                    break
            except _Fatal as e:
                self._emit(e.kind, str(e))
                break
            except _Retry as e:
                reason = str(e) or reason
            except (OSError, DvripError) as e:
                if not self._running:
                    break
                reason = net_reason(e) if isinstance(e, OSError) else str(e)
            except Exception as e:  # noqa: BLE001
                # falha inesperada: para (a UI volta a Conectar) em vez de
                # repetir um login sem saber o que a camera recebeu
                self._emit(FATAL, f"Erro inesperado no DVRIP: {type(e).__name__}")
                break
            finally:
                self._teardown()
            if not self._running:
                break
            if self._live and time.monotonic() - self._live_since > self.LIVE_RESET:
                attempt = 0
            attempt += 1
            delay = min(2 ** attempt, self.MAX_BACKOFF)
            self._emit(RECONNECTING, f"{reason} — nova tentativa em {delay}s")
            self._wake.wait(delay)
        self._running = False

    def _attempt(self):
        self._emit(CONNECTING, f"Conectando a {self.host} (DVRIP)…")
        sess = DvripSession(self.host, self._password, user=self.user, port=self.port,
                            name=self.name, allow_empty=self._allow_empty)
        self._session = sess
        after_busy, self._after_busy = self._after_busy, False
        if after_busy and not self._proven and sess.last_login_uncertain():
            # o login que esperamos caiu sem veredito: nao reenviar a senha
            raise _Fatal(FATAL, MESSAGES[AUTH_UNKNOWN])
        try:
            sess.login()
        except DvripError as e:
            self._login_failed(e)
        self._proven = True
        self.channels = sess.channels
        if not self._running:
            return
        self._open_any(sess)
        self._stream(sess)

    def _login_failed(self, e):
        """Decide se a falha de login permite nova tentativa sozinho."""
        if e.kind == LOGIN_BUSY:
            self._after_busy = True
            raise _Retry(str(e))  # nada foi enviado a camera
        if e.kind == OFFLINE:
            raise _Retry(str(e))  # nada foi enviado a camera
        if e.kind in DVRIP_AUTH_KINDS:
            raise _Fatal(AUTH_FAILED, str(e))
        if e.kind == NEED_PASSWORD:
            raise _Fatal(NEED_PASSWORD, "A câmera exige senha")
        if e.kind == AUTH_UNKNOWN and self._proven:
            raise _Retry("Login DVRIP sem resposta")
        raise _Fatal(FATAL, str(e))

    def _fallback_main(self):
        self.stream = MAIN
        self._emit(CONNECTING, "Qualidade reduzida indisponível; usando a principal")

    def _params(self, stream):
        return {"Channel": self.channel, "CombinMode": "NONE", "StreamType": stream, "TransMode": "TCP"}

    def _open_any(self, sess):
        """Abre o video na mesma sessao: streams (Extra1 -> Main) dentro de
        cada modo; socket principal primeiro, socket de dados como fallback
        enquanto nenhum modo entregou video. Sem login novo aqui."""
        modes = [self._mode]
        if self._mode == MODE_MAIN and not self._mode_ok:
            modes.append(MODE_DATA)
        streams = [self.stream] + ([MAIN] if self.stream == EXTRA else [])
        last = None
        for mode in modes:
            for stream in streams:
                try:
                    if mode == MODE_MAIN:
                        self._open_main(sess, stream)
                    else:
                        self._open_data(sess, stream)
                except _Refused as e:
                    last = e
                    if mode == MODE_DATA:
                        self._close_data()
                    continue
                if stream != self.stream:
                    self._fallback_main()
                self._mode = mode
                self._opened = (mode, stream)
                self._emit(CONNECTING, "Aguardando vídeo (DVRIP)…")
                return
        raise _Fatal(FATAL, str(last))

    def _open_main(self, sess, stream):
        """Modo python-dvr: Claim (1413, com resposta) e Start (1410) no socket
        autenticado; a midia (1412) chega nele."""
        try:
            reply = sess.request(MSG_MONITOR_CLAIM, {
                "Name": "OPMonitor",
                "OPMonitor": {"Action": "Claim", "Parameter": self._params(stream)},
            }, timeout=self.CLAIM_TIMEOUT)
        except DvripError:
            # sem resposta: a sessao caiu. Proxima tentativa (credencial ja
            # comprovada) vai direto ao socket de dados
            if not self._mode_ok:
                self._mode = MODE_DATA
            raise _Retry("A câmera não respondeu ao pedido de vídeo ao vivo") from None
        ret = reply_ret(reply)
        if ret not in RET_OK:
            raise _refused(ret)
        sock = sess.stream_on_main()
        reader = _Reader(sock)
        try:
            sess.send_nowait(MSG_MONITOR, {
                "Name": "OPMonitor",
                "OPMonitor": {"Action": "Start", "Parameter": self._params(stream)},
            })
            # o python-dvr nao espera a resposta do Start: aceita 1411 ou ja a
            # midia; sem nada por START_WAIT, segue e o vigia decide
            sock.settimeout(0.2)
            end = time.monotonic() + self.START_WAIT
            while time.monotonic() < end and self._running:
                pkt = reader.peek()
                if pkt is None:
                    continue
                msgid, data = pkt
                if msgid == MSG_MONITOR_DATA:
                    break
                reader.drop()
                if msgid == MSG_MONITOR + 1:
                    ret = reply_ret(decode_json(data))
                    if ret not in RET_OK:
                        sess.end_stream()
                        raise _refused(ret)
                    break
        except (OSError, DvripError) as e:
            raise _Retry(net_reason(e) if isinstance(e, OSError) else str(e)) from None
        self._sock = sock
        self._reader = reader

    def _open_data(self, sess, stream):
        """Fluxo 4.8.1 do documento: socket de dados com claim (1413)."""
        sock = sess.open_data_socket()
        self._sock = sock
        if not self._running:
            raise _Retry("")
        sid = "0x%08X" % sess.session_id
        body = {"Name": "OPMonitor", "SessionID": sid,
                "OPMonitor": {"Action": "Claim", "Parameter": self._params(stream)}}
        sock.settimeout(REPLY_TIMEOUT)
        sock.sendall(pack_packet(sess.session_id, 0, MSG_MONITOR_CLAIM, body))
        try:
            for _ in range(4):
                pkt = read_packet(sock, MAX_JSON)
                if pkt.msgid in (MSG_MONITOR_CLAIM, MSG_MONITOR_CLAIM + 1):
                    break
            else:
                raise _Refused("A câmera não aceitou o vídeo ao vivo pela porta DVRIP")
        except socket.timeout:
            raise _Refused("A câmera não respondeu ao pedido de vídeo ao vivo") from None
        ret = reply_ret(decode_json(pkt.data))
        if ret not in RET_OK:
            raise _refused(ret)
        reply = sess.request(MSG_MONITOR, {
            "Name": "OPMonitor",
            "OPMonitor": {"Action": "Start", "Parameter": self._params(stream)},
        })
        ret = reply_ret(reply)
        if ret not in RET_OK:
            raise _refused(ret)
        self._reader = _Reader(sock)

    def _stream(self, sess):
        main_mode = self._mode == MODE_MAIN
        self._sock.settimeout(1.0)
        reader = self._reader
        parser = FrameParser(audio=True)
        last_au = last_ka = time.monotonic()
        ka_period = max(3, sess.alive_interval * 3 // 4)
        while self._running:
            now = time.monotonic()
            if now - last_au > self.STALL_SECS:
                if self.stream == EXTRA and not self._extra_ok:
                    self._fallback_main()  # Extra1 aceito mas mudo: proxima vez Main
                elif main_mode and not self._mode_ok:
                    self._mode = MODE_DATA  # socket principal mudo: proxima vez o de dados
                raise _Retry(f"Sem vídeo ha {self.STALL_SECS}s")
            if main_mode:
                if now - last_ka >= ka_period:
                    # so envia: a resposta (1007) chega no meio da midia e e descartada
                    sess.send_nowait(MSG_KEEPALIVE, {"Name": "KeepAlive"})
                    last_ka = now
            elif not sess.logged_in:
                raise _Retry("Sessão DVRIP caiu")
            pkt = reader.next()
            if pkt is None:
                continue
            msgid, data = pkt
            if msgid != MSG_MONITOR_DATA or not data:
                continue
            for frame in parser.feed(data):
                if not self._running:
                    return
                if isinstance(frame, AudioFrame):
                    # nao conta em last_au: so audio ainda e video parado
                    if self._live:
                        self.on_audio_frame(frame.payload, frame.sample_rate_hz)
                    continue
                self._deliver(frame)
                last_au = time.monotonic()
            if parser.unsupported_codec and self.codec is None:
                raise _Fatal(FATAL, "Codec de vídeo não suportado (DVRIP)")

    def _deliver(self, frame):
        if frame.codec != self.codec:
            self.codec = frame.codec  # antes do on_codec e do AU: gravacao le este campo
            self.on_codec(frame.codec)
        now = time.monotonic()
        if self._t0 is None:
            self._t0 = now
        # ritmo pelo fps do quadro, realinhado ao relogio se desviar >1 s;
        # cresce sempre (inclusive entre reconexoes): o muxer exige
        wall = int((now - self._t0) * 1_000_000)
        pts = self._last_pts + 1_000_000 // max(frame.fps, 1)
        if self._last_pts < 0 or abs(wall - pts) > 1_000_000:
            pts = max(wall, self._last_pts + 1)
        self._last_pts = pts
        if self.stream == EXTRA:
            self._extra_ok = True
        self._mode_ok = True
        if not self._live:
            self._live = True
            self._live_since = now
            name = "H.264" if self.codec == "h264" else "H.265"
            self._emit(LIVE, f"Ao vivo — vídeo {name} (DVRIP)")
        if self._running:
            self.on_access_unit(frame.nals, pts)

    def _close_data(self):
        sock, self._sock = self._sock, None
        if sock is not None:
            close_socket(sock)

    def _teardown(self):
        sess, self._session = self._session, None
        opened, self._opened = self._opened, None
        self._reader = None
        if sess is None or opened is None or opened[0] == MODE_DATA:
            self._close_data()
        if sess is None:
            return
        if opened is not None and sess.logged_in:
            mode, stream = opened
            body = {"Name": "OPMonitor",
                    "OPMonitor": {"Action": "Stop", "Parameter": self._params(stream)}}
            try:
                if mode == MODE_MAIN:
                    sess.send_nowait(MSG_MONITOR, body)
                else:
                    sess.request(MSG_MONITOR, body, timeout=self.STOP_TIMEOUT)
            except DvripError:
                pass
        sess.logout()
        self._sock = None
