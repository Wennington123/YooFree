"""Cliente RTSP minimo para cameras Yoosee/GW, O-KAM/VeePai/QC12 e RTSP padrao.

Essas cameras Yoosee NAO falam RTSP padrao: o DESCRIBE responde 400 quando o
cliente manda Authorization, entao players prontos (VLC/ffmpeg/GStreamer) nao
leem o SDP. Mas SETUP + PLAY funcionam sem autenticacao. Aqui fazemos so o
necessario, em paridade com o cliente Android (app/.../rtsp/RtspClient.kt):

- keepalive (GET_PARAMETER, ou OPTIONS se o firmware recusar) a cada 10s: a
  HIipCamera derruba a sessao em ~15-20s sem ping, mesmo com video chegando;
- Digest (RFC 2617) e Basic quando a camera responde 401 e ha senha configurada;
- SETUP direto nos caminhos usuais (e nos av0_* das portas 10554/10555 do
  O-KAM/VeePai/QC12), com DESCRIBE e varredura de caminhos como plano B;
- codec decidido pelo SDP (rtpmap + sprop-parameter-sets) ou pelos primeiros
  pacotes RTP (CodecProbe), com direito a reversao se o palpite nao der quadro;
- reconexao automatica com backoff quando a conexao cai.

Perfil "rtsp" (cameras Xiongmai/XMEye, `Server: H264DVR`): essas falam RTSP
padrao com Digest obrigatorio. Fluxo completo OPTIONS -> DESCRIBE (SDP) ->
SETUP -> PLAY, video H.264 ou H.265 conforme o SDP. Mensagens nunca levam URL,
SDP ou senha (o caminho pode conter credenciais).

Reconexao (os dois perfis): erro de rede, timeout ou video parado repetem com
backoff, sem limite de tentativas (camera que oscila e normal na LAN). Param
de vez so os erros tipados de RtspFatal (senha, 404, codec...). Regra de ouro
da senha: o firmware XM bloqueia a conta apos poucas tentativas erradas, entao
NUNCA se gasta mais de um login com a mesma senha nao comprovada:
- 401 com senha = para na hora (AUTH_FAILED), sem repetir;
- conexao que cai depois de mandar Authorization e antes do veredito, com a
  senha ainda nao comprovada, tambem para: a camera pode ter contado a falha;
- depois do primeiro 200 autenticado a senha esta comprovada e reconectar com
  ela e seguro (um 401 posterior continua parando na primeira recusa).
"""

import base64
import hashlib
import re
import secrets
import socket
import threading
import time

from .h264 import H264Depacketizer
from .hevc import HevcDepacketizer

from urllib.parse import quote, unquote

UA = "LibVLC/2.2.6 (LIVE555 Streaming Media v2016.02.22)"
RTP_CLOCK = 90_000
KEEP_ALIVE_SECS = 10
STALL_SECS = 10        # sem quadro por esse tempo = video parado, reconecta
CONNECT_TIMEOUT = 4    # LAN responde em ms; curto para o stop nao demorar
MAX_BACKOFF = 30       # teto da espera entre tentativas (2, 4, 8, 16, 30...)
MAX_PENDING_VIDEO = 48  # teto de pacotes guardados esperando o veredito de codec
GUESS_TIMEOUT_SECS = 9  # palpite de codec sem access unit: troca para o outro

# Estados tipados entregues em on_state(kind, msg). A UI decide pelo kind;
# o texto e so para mostrar.
CONNECTING = "connecting"        # abrindo conexao / handshake
LIVE = "live"                    # primeiro quadro chegou
RECONNECTING = "reconnecting"    # caiu ou fora do ar; nova tentativa agendada
NEED_PASSWORD = "need_password"  # camera pede senha e nao ha senha
AUTH_FAILED = "auth_failed"      # camera recusou a senha (nao repetir!)
NOT_FOUND = "not_found"          # caminho RTSP inexistente (404)
FATAL = "fatal"                  # outro erro que nao adianta repetir
STOP_KINDS = (NEED_PASSWORD, AUTH_FAILED, NOT_FOUND, FATAL)

# marcador do caminho trocado pela senha so em memoria (nunca vai a disco)
PASSWORD_MARKER = "{senha}"

PROFILE_YOOSEE = "yoosee"
PROFILE_RTSP = "rtsp"
DEFAULT_PATHS = {
    PROFILE_YOOSEE: "onvif1",
    # formato usual do firmware XM; stream=1 e o substream
    PROFILE_RTSP: "user=admin&password=&channel=1&stream=0.sdp",
}

# Perfil O-KAM/VeePai/QC12: portas 10554/10555, caminhos av0_*.
OKAM_PATHS = (
    "/tcp/av0_0",
    "/udp/av0_0",
    "/tcp/av0_1",
    "/udp/av0_1",
    "/TCP/av0_0",
    "/UDP/av0_0",
)

# Caminhos RTSP usados por firmwares Yoosee/GW e clones ONVIF (paridade com o
# Android). O SETUP direto tenta os primeiros; o resto e varredura de ultimo
# recurso, cada caminho numa conexao nova.
CANDIDATE_PATHS = (
    "/onvif1/track1",
    "/onvif1",
    "/track1",
    "/live/ch0",
    "/videoMain",
    "/media/video1",
    "/h264/ch1/main/av_stream",
    "/cam/realmonitor?channel=1&subtype=0",
    "/Streaming/Channels/101",
    "/11",
    "/12",
)

TRANSPORTS = (
    "RTP/AVP/TCP;unicast;interleaved=0-1",
    'RTP/AVP/TCP;unicast;interleaved=0-1;mode="PLAY"',
)


class RtspFatal(Exception):
    """Erro que nao adianta repetir (senha errada, caminho inexistente...)."""

    def __init__(self, msg, kind=FATAL):
        super().__init__(msg)
        self.kind = kind


class CodecProbe:
    """Descobre pelos primeiros pacotes RTP se a camera manda H.265 ou H.264.

    Port do CodecProbe.kt: usa cabecalhos que nao colidem entre os formatos
    (SPS/PPS/IDR de AVC vs VPS/SPS/PPS de HEVC, FU-A vs FU HEVC).
    """

    def __init__(self, min_votes=6):
        self.min_votes = min_votes
        self.verdict = None
        self._hevc = 0
        self._avc = 0

    def observe(self, first_byte, length):
        if self.verdict is not None or length < 1:
            return None
        b = first_byte & 0xFF
        if b in (0x67, 0x68, 0x65):
            self._avc += 2
        elif b in (0x40, 0x42, 0x44):
            self._hevc += 2
        elif b in (0x5C, 0x7C):
            self._avc += 3  # FU-A
        elif b == 0x62:
            self._hevc += 3  # FU HEVC
        elif ((b >> 1) & 0x3F) == 49:
            self._hevc += 1
        elif (b & 0x1F) == 28:
            self._avc += 1
        if max(self._hevc, self._avc) < self.min_votes:
            return None
        self.verdict = "hevc" if self._hevc > self._avc else "h264"
        return self.verdict


def fill_password(path, password):
    """Troca o marcador {senha} pela senha codificada (so em memoria).

    Uma passada so: senha que contem o proprio marcador nao recursa. quote()
    com safe="" escapa &, =, #, espaco e nao-ASCII, que quebrariam a query.
    """
    if not path or PASSWORD_MARKER not in path:
        return path
    return path.replace(PASSWORD_MARKER, quote(password or "", safe=""))


def extract_password(path):
    """Tira do caminho um password=<valor> preenchido para nao ir a disco.

    Devolve (caminho com {senha}, senha decodificada ou None se nao havia).
    """
    if not path:
        return path, None
    found = None
    parts = path.split("&")
    for i, part in enumerate(parts):
        key, eq, val = part.partition("=")
        if eq and key.lower() == "password" and val and val != PASSWORD_MARKER:
            found = unquote(val)
            parts[i] = key + "=" + PASSWORD_MARKER
    return "&".join(parts), found


def substream_path(path):
    """Caminho do substream (stream=1) se for o formato XM; senao None."""
    if path and "channel=" in path and re.search(r"(^|&)stream=0\.sdp$", path):
        return path[: -len("stream=0.sdp")] + "stream=1.sdp"
    return None


def _md5(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _status(resp):
    m = re.match(r"RTSP/\d\.\d\s+(\d{3})", resp)
    if not m:
        raise ConnectionError("resposta RTSP invalida ou conexão fechada")
    return int(m.group(1))


def _header(resp, name):
    m = re.search(rf"^{name}:[ \t]*(.*?)\r?$", resp, re.I | re.M)
    return m.group(1).strip() if m else ""


def _b64(text):
    try:
        clean = text.strip().strip('"')
        if not clean:
            return b""
        return base64.b64decode(clean + "=" * (-len(clean) % 4))
    except ValueError:
        return b""


def _codec_from_nal(nal):
    if not nal:
        return None
    b = nal[0]
    if (b & 0x1F) in (7, 8):
        return "h264"
    if ((b >> 1) & 0x3F) in (32, 33, 34):
        return "hevc"
    return None


def _absolute_url(control, base, host, port):
    if not control or control == "*":
        return None
    if control.lower().startswith("rtsp://"):
        return control
    authority = host if port == 554 else f"{host}:{port}"
    if control.startswith("/"):
        return f"rtsp://{authority}{control}"
    return base.rstrip("/") + "/" + control.lstrip("/")


def parse_sdp(sdp, base, host, port=554):
    """SDP -> dict com URLs das trilhas, PTs e codec/CSD (paridade com o
    SdpParser.kt do Android: multiplos PTs, rtpmap e sprop)."""
    section = ""
    video_control = None
    audio_control = None
    video_pts = []
    audio_pts = []
    rtpmap = {}
    video_codec = None
    sps = pps = vps = None

    for raw in sdp.splitlines():
        line = raw.strip()
        if line.startswith("m=video "):
            section = "video"
            for token in line.split()[3:]:
                if token.isdigit():
                    pt = int(token)
                    if pt not in video_pts:
                        video_pts.append(pt)
        elif line.startswith("m=audio "):
            section = "audio"
            for token in line.split()[3:]:
                if token.isdigit():
                    pt = int(token)
                    if pt not in audio_pts:
                        audio_pts.append(pt)
        elif line.lower().startswith("a=rtpmap:"):
            m = re.match(r"^a=rtpmap:(\d+)\s+([^/\s]+)", line, re.I)
            if not m:
                continue
            pt, enc = int(m.group(1)), m.group(2).upper()
            rtpmap[pt] = enc
            if section == "video" and video_codec is None:
                if enc in ("H264", "AVC", "X264"):
                    video_codec = "h264"
                elif enc in ("H265", "HEVC"):
                    video_codec = "hevc"
        elif line.lower().startswith("a=control:"):
            target = line.split(":", 1)[1].strip()
            url = _absolute_url(target, base, host, port)
            if section == "video" and video_control is None:
                video_control = url
            elif section == "audio" and audio_control is None:
                audio_control = url
        elif line.lower().startswith("a=fmtp:"):
            m = re.search(r"sprop-parameter-sets=([^;\s]+)", line)
            if m:
                parts = m.group(1).split(",")
                if len(parts) >= 2:
                    sps, pps = _b64(parts[0]), _b64(parts[1])
                    if video_codec is None and sps:
                        video_codec = _codec_from_nal(sps)
            for key, setter in (
                ("sprop-vps", "vps"), ("sprop-sps", "sps"), ("sprop-pps", "pps")
            ):
                m = re.search(rf"(?:^|[;\s]){key}=([^;\s]+)", line)
                if not m:
                    continue
                val = _b64(m.group(1))
                if setter == "vps":
                    vps = val
                elif setter == "sps":
                    sps = val
                    if video_codec is None and sps:
                        video_codec = _codec_from_nal(sps)
                else:
                    pps = val

    if not video_pts:
        video_pts = [pt for pt, enc in rtpmap.items()
                     if enc in ("H264", "H265", "HEVC", "AVC", "X264")]
    if not audio_pts:
        audio_pts = [pt for pt, enc in rtpmap.items()
                     if enc.startswith(("PCMA", "PCMU")) or enc == "G711"]
    return {
        "video_url": video_control,
        "audio_url": audio_control,
        "video_pts": set(video_pts),
        "audio_pts": set(audio_pts),
        "video_codec": video_codec,
        "sps": sps,
        "pps": pps,
        "vps": vps,
    }


def _parse_sdp(sdp, base, host="", port=554):
    """Compatibilidade: (codec, pt, control, sprop) do video."""
    info = parse_sdp(sdp, base, host, port)
    codec = info["video_codec"]
    if codec is None:
        raise RtspFatal("Codec de vídeo não suportado no SDP")
    if codec == "h264":
        sprop = [x for x in (info["sps"], info["pps"]) if x]
    else:
        sprop = [x for x in (info["vps"], info["sps"], info["pps"]) if x]
    control = info["video_url"]
    if not control:
        control = base
    pt = min(info["video_pts"]) if info["video_pts"] else None
    return codec, pt, control, sprop


def _parse_challenge(header):
    """Transforma 'Digest realm="x", nonce="y", qop="auth"' em dict."""
    return {
        m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3))
        for m in re.finditer(r'(\w+)=(?:"([^"]*)"|([^,\s]+))', header or "")
    }


def _aggregate_url(target):
    """Remove o sufixo da trilha para obter a URL agregada da sessao."""
    target = re.sub(r"/trackID=\d+$", "", target)
    return re.sub(r"/track\d+$", "", target)


def _interleaved_channel(resp):
    transport = _header(resp, "Transport")
    m = re.search(r"interleaved=(\d+)", transport)
    return int(m.group(1)) if m else 0


def _net_reason(e):
    """Texto curto (sem URL) para erro de rede/timeout."""
    if isinstance(e, socket.timeout):
        return "Sem resposta da câmera"
    if isinstance(e, ConnectionRefusedError):
        return "Câmera fora do ar (conexão recusada)"
    if isinstance(e, (ConnectionError, RuntimeError)) and str(e):
        return str(e)[:1].upper() + str(e)[1:80]
    if isinstance(e, OSError):
        return f"Sem conexão ({e.strerror or type(e).__name__})"
    return f"Erro: {type(e).__name__}"


class RtspClient:
    """Conecta, recebe video HEVC/H.264, manda PTZ, tudo em sockets crus."""

    def __init__(
        self,
        host,
        port=554,
        path=None,
        on_access_unit=None,
        on_state=None,
        password="",
        user="admin",
        profile=PROFILE_YOOSEE,
        on_codec=None,
        name="",
    ):
        self.host = host
        self.port = port
        self.profile = profile
        self.path = (path or DEFAULT_PATHS[profile]).strip().lstrip("/") or "onvif1"
        self.codec = "hevc"  # o SDP/probe trocam conforme a camera
        self.on_access_unit = on_access_unit or (lambda nals, pts_us: None)
        # on_state(kind, msg): kind e uma das constantes de estado acima
        self.on_state = on_state or (lambda kind, msg: None)
        # on_codec(codec): codec conhecido ("hevc" ou "h264"), antes do video
        self.on_codec = on_codec or (lambda codec: None)
        self.name = name or host
        self.user = user or "admin"
        self.password = password or ""

        self._sock = None
        self._input = None
        self._output = None
        self._session = ""
        self._cseq = 0
        self._write_lock = threading.Lock()
        self._running = False
        self._thread = None
        self._first_ts = None
        self._depack = HevcDepacketizer()
        self._auth_challenge = None
        self._auth_basic = None
        self._auth_nc = 0
        self._cnonce = secrets.token_hex(16)
        # usados so pelo perfil rtsp; os padroes mantem o fluxo Yoosee igual
        self._channel = 0
        self._pt = None
        self._sprop = []
        self._sdp_codec = None
        self._sdp_video_pts = set()
        self._sdp_audio_pts = set()
        self._sdp_sps = None
        self._sdp_pps = None
        self._sdp_vps = None
        self._ka_method = "GET_PARAMETER"
        self._ka_url = None
        self._ka_401 = 0
        self._ka_retry = False
        self._live = False
        self._live_since = 0.0
        self._last_au = 0.0
        # senha comprovada = ja houve 200 a um request com Authorization
        self._auth_proven = False
        # Authorization enviado sem veredito ainda (senha nao comprovada)
        self._auth_pending = False
        self._codec_locked = False
        self._codec_guessed = False
        self._codec_locked_at = 0.0
        self._probe = CodecProbe()
        self._pending = []
        self._au_count = 0
        self._session_url = ""
        self.state = None

    @property
    def base_url(self):
        if self.port == 554:
            return f"rtsp://{self.host}/{self.path}"
        return f"rtsp://{self.host}:{self.port}/{self.path}"

    # mantido por compatibilidade com o resto do codigo
    @property
    def url(self):
        return self.base_url

    def _url_for(self, path):
        return _absolute_url(path, self.base_url, self.host, self.port) or self.base_url

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._run, name=f"rtsp-{self.name}", daemon=True
        )
        self._thread.start()

    def stop(self):
        """Pede a parada sem bloquear; join() espera a thread sair."""
        self._running = False
        self._close_socket()

    def join(self, timeout=None):
        if self._thread is not None:
            self._thread.join(timeout)

    @property
    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def is_keyframe(self, nals):
        return self._depack.is_keyframe(nals)

    def _emit(self, kind, msg):
        # depois do stop nada sobe para a UI (o dono pode ja ter sido destruido)
        if self._running:
            self.state = kind
            self.on_state(kind, msg)

    # ---------------------------------------------------------------- interno

    def _close_socket(self):
        try:
            if self._sock:
                self._sock.close()
        except OSError:
            pass

    def _drop_socket(self):
        self._close_socket()
        self._sock = None
        self._input = None
        self._output = None
        self._session = ""

    def _connect_socket(self):
        self._emit(CONNECTING, f"Conectando a {self.host}…")
        s = socket.socket()
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        s.settimeout(CONNECT_TIMEOUT)
        self._sock = s  # antes do connect: o stop() consegue fechar
        if not self._running:
            return False
        s.connect((self.host, self.port))
        s.settimeout(5)
        self._input = s.makefile("rb", buffering=0)
        self._output = s.makefile("wb", buffering=0)
        self._session = ""
        # nonce de conexao anterior nao vale: comeca sem Authorization
        self._auth_challenge = None
        self._auth_basic = None
        self._auth_nc = 0
        self._auth_pending = False
        return True

    def _ensure_connected(self):
        if self._sock is None or self._sock.fileno() < 0:
            self._drop_socket()
            self._connect_socket()

    def _run(self):
        """Conecta e, se cair, tenta de novo com backoff (sem limite)."""
        attempt = 0
        while self._running:
            self._live = False
            reason = "Conexão caiu"
            try:
                self._connect_and_stream()
                if not self._running:
                    break
            except RtspFatal as e:
                self._emit(e.kind, str(e))
                break
            except Exception as e:  # noqa: BLE001
                if not self._running:
                    break
                if self._auth_pending and not self._auth_proven:
                    # caiu no meio do login: a camera pode ter contado uma
                    # tentativa errada; repetir sozinho arriscaria o bloqueio
                    self._emit(
                        FATAL,
                        "A conexão caiu durante o login. Para não arriscar "
                        "bloquear a conta, conecte de novo manualmente",
                    )
                    break
                reason = _net_reason(e)
            finally:
                self._drop_socket()

            # sessao com video por um bom tempo = conexao boa; zera o backoff
            if self._live and time.time() - self._live_since > 30:
                attempt = 0
            attempt += 1
            delay = min(2 ** attempt, MAX_BACKOFF)
            self._emit(RECONNECTING, f"{reason} — nova tentativa em {delay}s")
            end = time.time() + delay
            while self._running and time.time() < end:
                time.sleep(0.2)
        self._running = False

    def _reset_attempt(self):
        """Zera o estado por tentativa de conexao."""
        self._sdp_codec = None
        self._sdp_video_pts = set()
        self._sdp_audio_pts = set()
        self._sdp_sps = self._sdp_pps = self._sdp_vps = None
        self._sprop = []
        self._pt = None
        self._channel = 0
        self._codec_locked = False
        self._codec_guessed = False
        self._codec_locked_at = 0.0
        self._probe = CodecProbe()
        self._pending = []
        self._first_ts = None
        self._au_count = 0
        self._ka_method = "GET_PARAMETER"
        self._ka_url = None
        self._ka_401 = 0
        self._ka_retry = False
        self._live = False
        self._last_au = time.time()

    def _connect_and_stream(self):
        self._reset_attempt()
        if self.profile == PROFILE_RTSP:
            self._connect_socket()
            self._setup_rtsp()
            self._stream_loop()
            return

        self._connect_socket()
        self._session_url = self.base_url
        okam_first = []
        if self.port in (10554, 10555):
            okam_first = [self._url_for(p) for p in OKAM_PATHS]
        direct = []
        for target in okam_first + [
            f"{self.base_url}/track1", self.base_url, self._url_for("/media/video1")
        ]:
            if target not in direct:
                direct.append(target)

        # 1) SETUP direto, sem DESCRIBE: em firmwares Yoosee/GW (HIipCamera) o
        #    DESCRIBE cobra auth e empoisona a conexao. DESCRIBE e plano B.
        code, resp = self._run_setup(direct)

        if code != 200:
            # 2) Plano B: DESCRIBE numa conexao nova (a atual pode ter sido
            #    fechada/envenenada pelos SETUPs recusados).
            self._drop_socket()
            self._connect_socket()
            video_url = None
            try:
                r, body = self._request("DESCRIBE", self.base_url, ["Accept: application/sdp"])
                if _status(r) == 200 and body:
                    base = (_header(r, "Content-Base") or _header(r, "Content-Location")
                            or self.base_url)
                    info = self._apply_sdp(body.decode("utf-8", "replace"), base)
                    video_url = info["video_url"]
            except RtspFatal:
                raise
            except (ConnectionError, OSError, socket.timeout):
                pass
            sdp_targets = []
            for target in [video_url] + direct:
                if target and target not in sdp_targets:
                    sdp_targets.append(target)
            self._drop_socket()
            self._connect_socket()
            code, resp = self._run_setup(sdp_targets)

        # 3) Ultimo recurso: varios firmwares so aceitam SETUP (ou DESCRIBE) em
        #    um caminho especifico (/live/ch0, /videoMain, /11...) e fecham a
        #    conexao nos outros; cada caminho ganha uma conexao nova.
        if code != 200:
            ordered = (OKAM_PATHS + CANDIDATE_PATHS if self.port in (10554, 10555)
                       else CANDIDATE_PATHS + OKAM_PATHS)
            extra = []
            for p in ordered:
                target = self._url_for(p)
                if target not in direct and target not in extra:
                    extra.append(target)
            code, resp = self._scan_targets(extra)

        if code != 200:
            if code in (401, 403):
                if not self.password:
                    raise RtspFatal("A câmera pede senha", NEED_PASSWORD)
                raise RtspFatal(
                    "Senha incorreta (a câmera recusou). Não vou repetir para não "
                    "bloquear a conta", AUTH_FAILED,
                )
            if code == 404:
                raise RtspFatal("Caminho RTSP não encontrado (404)", NOT_FOUND)
            if code < 0 or code >= 500:
                raise ConnectionError("a câmera não completou o SETUP")
            raise RtspFatal(f"A câmera recusou o SETUP (codigo {code})")

        self._session = _header(resp, "Session").split(";")[0].strip()
        self._channel = _interleaved_channel(resp)
        if not self._ka_url:
            self._ka_url = self._session_url or self.base_url
        # PLAY sem exigir resposta: algumas cameras ja mandam frame na hora.
        self._request("PLAY", self._ka_url or self.base_url, [], read_response=False)
        self._emit(CONNECTING, "Aguardando vídeo…")
        self._stream_loop()

    def _run_setup(self, targets):
        """Tenta SETUP em alvos x transportes; devolve (codigo, resposta)."""
        code, resp = -1, ""
        for target in targets:
            for transport in TRANSPORTS:
                self._ensure_connected()
                try:
                    r, _ = self._request(
                        "SETUP", target,
                        [f"Transport: {transport}"],
                    )
                    code = _status(r)
                except RtspFatal:
                    raise
                except (ConnectionError, OSError, socket.timeout):
                    # camera fechou a conexao sem responder: tenta o proximo
                    self._drop_socket()
                    continue
                resp = r if code == 200 else resp
                if code == 200:
                    self._channel = _interleaved_channel(r)
                    self._session_url = _aggregate_url(target)
                    self._ka_url = self._session_url
                    return code, r
                if code >= 500 or code < 0:
                    continue
                # 4xx (404, 405, 454...): tenta o proximo alvo/transporte
                resp = r
        return code, resp

    def _scan_targets(self, targets):
        """Varredura de caminhos: DESCRIBE + SETUP em conexao nova por alvo."""
        last_code, last_resp = -1, ""
        for target in targets:
            self._drop_socket()
            self._connect_socket()
            video = None
            try:
                r, body = self._request("DESCRIBE", target, ["Accept: application/sdp"])
                if _status(r) == 200 and body:
                    base = (_header(r, "Content-Base") or _header(r, "Content-Location")
                            or target)
                    info = self._apply_sdp(body.decode("utf-8", "replace"), base)
                    video = info["video_url"]
            except RtspFatal:
                raise
            except (ConnectionError, OSError, socket.timeout):
                pass
            self._drop_socket()
            self._connect_socket()
            setup_targets = []
            for t in [video, target]:
                if t and t not in setup_targets:
                    setup_targets.append(t)
            code, resp = self._run_setup(setup_targets)
            last_code, last_resp = code, resp
            if code == 200:
                return code, resp
        return last_code, last_resp

    def _apply_sdp(self, sdp, base):
        info = parse_sdp(sdp, base, self.host, self.port)
        self._sdp_codec = info["video_codec"]
        self._sdp_video_pts = info["video_pts"]
        self._sdp_audio_pts = info["audio_pts"]
        self._sdp_sps, self._sdp_pps, self._sdp_vps = info["sps"], info["pps"], info["vps"]
        if self._sdp_codec is not None:
            self._lock_codec(self._sdp_codec, source="SDP")
        return info

    # ------------------------------------------------- perfil rtsp (XMEye)

    def _setup_rtsp(self):
        """OPTIONS -> DESCRIBE -> SETUP -> PLAY, com Digest/Basic quando pedido."""
        if not self.path.isascii() or any(c.isspace() for c in self.path):
            raise RtspFatal("Caminho RTSP com caracteres inválidos")
        url = self.base_url
        self._session_url = url
        resp, _ = self._request("OPTIONS", url)
        if (_status(resp) == 200
                and "GET_PARAMETER" not in _header(resp, "Public").upper()):
            self._ka_method = "OPTIONS"

        resp, body = self._request("DESCRIBE", url, ["Accept: application/sdp"])
        code = _status(resp)
        if code == 404:
            raise RtspFatal("Caminho RTSP não encontrado (404)", NOT_FOUND)
        if code >= 500:
            raise ConnectionError(f"a câmera respondeu {code} ao DESCRIBE")
        if code != 200:
            raise RtspFatal(f"A câmera recusou o DESCRIBE (codigo {code})")
        base = _header(resp, "Content-Base") or _header(resp, "Content-Location") or url
        if not body:
            raise RtspFatal("A câmera respondeu DESCRIBE sem SDP")
        info = self._apply_sdp(body.decode("utf-8", "replace"), base)
        control = info["video_url"] or url
        self._pt = None
        if len(info["video_pts"]) == 1:
            self._pt = next(iter(info["video_pts"]))
        if not self._codec_locked:
            # Sem codec no SDP: o probe decide pelos primeiros pacotes; usa o
            # HEVC como suposicao inicial para o player nao ficar parado.
            self.codec = "hevc"
            self.on_codec("hevc")

        resp, _ = self._request(
            "SETUP", control, ["Transport: RTP/AVP/TCP;unicast;interleaved=0-1"]
        )
        code = _status(resp)
        if code == 404:
            raise RtspFatal("Caminho RTSP não encontrado (404)", NOT_FOUND)
        if code >= 500:
            raise ConnectionError(f"a câmera respondeu {code} ao SETUP")
        if code != 200:
            raise RtspFatal(f"A câmera recusou o SETUP (codigo {code})")
        self._session = _header(resp, "Session").split(";")[0].strip()
        self._channel = _interleaved_channel(resp)
        self._ka_url = base
        self._session_url = _aggregate_url(control)
        self._request("PLAY", base, ["Range: npt=0.000-"], read_response=False)
        if self._codec_locked:
            name = "H.264" if self.codec == "h264" else "H.265"
            self._emit(CONNECTING, f"Aguardando vídeo {name}…")
        else:
            self._emit(CONNECTING, "Aguardando vídeo…")

    def _request(self, method, url, headers=(), read_response=True):
        """Request RTSP com autenticacao Digest/Basic (no maximo 1 tentativa)."""
        line = f"{method} {url} RTSP/1.0"
        full = [f"User-Agent: {UA}", *headers]
        resp, body = self._send_and_read(line, full, read_response)
        if not read_response:
            return "", b""
        code = self._verdict(resp)
        if code == 401:
            if not self.password:
                raise RtspFatal("A câmera pede senha", NEED_PASSWORD)
            if self._auth_challenge is None and self._auth_basic is None:
                challenge = _header(resp, "WWW-Authenticate")
                if challenge.lower().startswith("basic"):
                    token = base64.b64encode(
                        f"{self.user}:{self.password}".encode("utf-8")
                    ).decode("ascii")
                    self._auth_basic = "Basic " + token
                elif challenge.lower().startswith("digest"):
                    self._auth_challenge = _parse_challenge(challenge)
                    self._auth_nc = 0
                else:
                    raise RtspFatal(
                        "A câmera pede um tipo de autenticacao não suportado"
                    )
                resp, body = self._send_and_read(line, full, read_response=True)
                code = self._verdict(resp)
            if code in (401, 403):
                raise RtspFatal(
                    "Senha incorreta (a câmera recusou). Não vou repetir para não "
                    "bloquear a conta", AUTH_FAILED,
                )
        elif code == 403:
            if not self.password:
                raise RtspFatal("A câmera pede senha", NEED_PASSWORD)
            raise RtspFatal(
                "Senha incorreta (a câmera recusou). Não vou repetir para não "
                "bloquear a conta", AUTH_FAILED,
            )
        return resp, body

    def _send_and_read(self, line, headers, read_response=True):
        self._send(line, headers)
        if not read_response:
            return "", b""
        return self._read_response()

    def _verdict(self, resp):
        """Status da resposta; registra se a senha foi aceita."""
        code = _status(resp)  # resposta vazia = ConnectionError (rede)
        if self._auth_pending:
            self._auth_pending = False
            if code == 200:
                self._auth_proven = True
        return code

    def _read_response(self):
        """Le cabecalho + corpo (Content-Length), pulando RTP adiantado."""
        while True:
            first = self._input.read(1)
            if first != b"$":
                break
            hdr = self._read_exact(3)
            self._read_exact((hdr[1] << 8) | hdr[2])
        if not first:
            return "", b""
        resp = first.decode("ascii", "replace") + self._read_header()
        length = _header(resp, "Content-Length")
        n = int(length) if length.isdigit() else 0
        if n > 1 << 20:
            raise RtspFatal("Resposta RTSP grande demais")
        return resp, self._read_exact(n)

    def _read_exact(self, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = self._input.read(n - len(buf))
            if not chunk:
                raise ConnectionError("a câmera fechou a conexão")
            buf += chunk
        return bytes(buf)

    def _on_rtsp_reply(self, head):
        """Resposta assincrona (keepalive) no meio do video."""
        try:
            code = _status(head)
        except ConnectionError:
            return
        if code == 405:
            self._ka_method = "OPTIONS"  # firmware recusou GET_PARAMETER
            return
        if code in (454,):
            raise ConnectionError("sessão expirada (keepalive 454)")
        if code != 401:
            self._ka_401 = 0
            if code >= 400:
                raise ConnectionError(f"keepalive recusado ({code})")
            return
        # nonce expirado: aceita UM desafio novo; o segundo 401 seguido para
        self._ka_401 += 1
        m = re.search(r"^WWW-Authenticate:\s*(Digest\s.*?)\r?$", head, re.I | re.M)
        if self._ka_401 > 1 or not m:
            raise RtspFatal("A câmera recusou a autenticacao do keepalive")
        self._auth_challenge = _parse_challenge(m.group(1))
        self._auth_nc = 0
        self._ka_retry = True  # reenvia ja com o nonce novo

    def _auth_header(self, method, uri):
        if self._auth_basic:
            return self._auth_basic
        if not (self._auth_challenge and self.password):
            return None
        ch = self._auth_challenge
        realm = ch.get("realm", "")
        nonce = ch.get("nonce", "")
        qop = ch.get("qop", "")
        algo = ch.get("algorithm", "MD5").upper()
        if algo != "MD5":  # as cameras usam MD5; SHA-256 fica de fora
            return None
        ha1 = _md5(f"{self.user}:{realm}:{self.password}")
        ha2 = _md5(f"{method}:{uri}")
        self._auth_nc += 1
        nc = f"{self._auth_nc:08x}"
        if "auth" in qop:
            response = _md5(f"{ha1}:{nonce}:{nc}:{self._cnonce}:auth:{ha2}")
            return (
                f'Digest username="{self.user}", realm="{realm}", nonce="{nonce}", '
                f'uri="{uri}", response="{response}", qop=auth, nc={nc}, '
                f'cnonce="{self._cnonce}"'
            )
        response = _md5(f"{ha1}:{nonce}:{ha2}")
        return (
            f'Digest username="{self.user}", realm="{realm}", nonce="{nonce}", '
            f'uri="{uri}", response="{response}"'
        )

    def _send(self, line, headers):
        with self._write_lock:
            self._cseq += 1
            parts = [line, f"CSeq: {self._cseq}"]
            if self._session:
                parts.append(f"Session: {self._session}")
            parts.extend(headers)
            parts = [p for p in parts if p]
            try:
                method, uri = line.split(" ")[0], line.split(" ")[1]
                auth = self._auth_header(method, uri)
                if auth:
                    parts.append(f"Authorization: {auth}")
                    if not self._auth_proven:
                        self._auth_pending = True
            except IndexError:
                pass
            self._output.write(("\r\n".join(parts) + "\r\n\r\n").encode("utf-8", "replace"))

    def _read_header(self):
        buf = bytearray()
        while len(buf) < 16384:
            b = self._input.read(1)
            if not b:
                break
            buf += b
            if buf.endswith(b"\r\n\r\n"):
                break
        return buf.decode("ascii", "replace")

    def _lock_codec(self, codec, guessed=False, source="probe"):
        """Fecha o veredito do codec e remonta o que chegou antes dele."""
        initial = not self._codec_locked
        self._codec_locked = True
        self._codec_guessed = guessed
        self._codec_locked_at = time.time()
        self.codec = "h264" if codec == "h264" else "hevc"
        self._depack = (H264Depacketizer() if self.codec == "h264"
                        else HevcDepacketizer())
        self.on_codec(self.codec)
        if initial:
            pending, self._pending = self._pending, []
            for payload, marker, ts in pending:
                au = self._depack.on_rtp_payload(payload, marker, ts)
                if au is not None:
                    self._emit_au(au)
        else:
            # Reversao de palpite: descarta o que estava no depacketizer antigo.
            self._pending = []
            self._first_ts = None

    def _sprop_params(self):
        if self.codec == "h264":
            return [x for x in (self._sdp_sps, self._sdp_pps) if x]
        return [x for x in (self._sdp_vps, self._sdp_sps, self._sdp_pps) if x]

    def _stream_loop(self):
        s = self._sock
        s.settimeout(1.0)
        pending = b""
        last_alive = time.time()
        # vigia: conta do PLAY; so AU entregue zera (keepalive/lixo nao contam)
        self._last_au = time.time()

        while self._running:
            if time.time() - self._last_au > STALL_SECS:
                raise ConnectionError(f"sem vídeo ha {STALL_SECS}s")
            if (self._codec_locked and self._codec_guessed and self._au_count == 0
                    and time.time() - self._codec_locked_at > GUESS_TIMEOUT_SECS):
                other = "hevc" if self.codec == "h264" else "h264"
                self._lock_codec(other, guessed=False, source="reversão")
            # o ping vai mesmo com video chegando: a camera expira a sessao
            if time.time() - last_alive >= KEEP_ALIVE_SECS or self._ka_retry:
                self._ka_retry = False
                self._keep_alive()
                last_alive = time.time()
            try:
                chunk = s.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            if not chunk:
                break

            data = pending + chunk
            off = 0
            n = len(data)
            while off + 4 <= n:
                if data[off] == 0x24:  # '$' interleaved
                    channel = data[off + 1]
                    length = (data[off + 2] << 8) | data[off + 3]
                    if off + 4 + length > n:
                        break
                    if channel == self._channel:
                        self._handle_rtp(data[off + 4:off + 4 + length])
                    off += 4 + length
                else:
                    # resposta RTSP textual (ex.: do PLAY/keepalive) — pula o cabecalho
                    end = data.find(b"\r\n\r\n", off)
                    if end < 0:
                        break
                    head = data[off:end + 4].decode("ascii", "replace")
                    length = _header(head, "Content-Length")
                    body = int(length) if length.isdigit() else 0
                    if end + 4 + body > n:
                        break
                    self._on_rtsp_reply(head)
                    off = end + 4 + body
            pending = data[off:]

    def _handle_rtp(self, pkt):
        if len(pkt) < 12:
            return
        b0 = pkt[0]
        if (b0 >> 6) != 2:
            return
        pt = pkt[1] & 0x7F
        # audio (G.711 ou PT anunciado no SDP) nao vai para o depacketizer de video
        if pt in (0, 8) or pt in self._sdp_audio_pts:
            return
        if self._sdp_video_pts and pt not in self._sdp_video_pts:
            return
        if self._pt is not None and pt != self._pt:
            return
        csrc = b0 & 0x0F
        has_ext = (b0 & 0x10) != 0
        marker = (pkt[1] & 0x80) != 0
        ts = int.from_bytes(pkt[4:8], "big")

        header = 12 + 4 * csrc
        if has_ext:
            if len(pkt) < header + 4:
                return
            ext_words = int.from_bytes(pkt[header + 2:header + 4], "big")
            header += 4 + 4 * ext_words
        if header >= len(pkt):
            return
        payload = pkt[header:]

        # Ainda nao sabemos se a camera manda H.265 ou H.264: o SDP tem
        # prioridade; senao os primeiros pacotes ficam guardados e sao
        # remontados em ordem assim que o probe decide.
        if not self._codec_locked:
            if self._sdp_codec is not None:
                self._lock_codec(self._sdp_codec, source="SDP")
            else:
                verdict = self._probe.observe(payload[0], len(payload))
                if verdict is not None:
                    self._lock_codec(verdict, source="probe")
                elif len(self._pending) >= MAX_PENDING_VIDEO:
                    # Stream sem cabecalho reconhecivel: mantem HEVC como
                    # palpite, reversivel se nenhum quadro aparecer.
                    self._lock_codec("hevc", guessed=True, source="palpite")
                else:
                    self._pending.append((payload, marker, ts))
                    return

        au = self._depack.on_rtp_payload(payload, marker, ts)
        if au is not None:
            self._emit_au(au)

    def _emit_au(self, au):
        if self._first_ts is None:
            self._first_ts = au.rtp_ts
        delta = (au.rtp_ts - self._first_ts) & 0xFFFFFFFF
        pts_us = delta * 1_000_000 // RTP_CLOCK
        nals = au.nals
        # parametros (SPS/PPS...) que so vieram no SDP entram antes do keyframe
        sprop = self._sprop_params()
        if sprop and self._depack.is_keyframe(nals) and not any(
            self._depack.nal_type(x) in self._depack.PARAM_TYPES for x in nals
        ):
            nals = sprop + list(nals)
        self._au_count += 1
        self._last_au = time.time()
        if not self._running:
            return
        if not self._live:
            self._live = True
            self._live_since = self._last_au
            name = "H.264" if self.codec == "h264" else "H.265"
            self._emit(LIVE, f"Ao vivo — vídeo {name}")
        self.on_access_unit(nals, pts_us)

    def _keep_alive(self):
        try:
            self._send(f"{self._ka_method} {self._ka_url or self.base_url} RTSP/1.0", [])
        except OSError:
            pass

    def send_ptz(self, command):
        if self.profile != PROFILE_YOOSEE:
            return  # PTZ e o SET_PARAMETER proprietario da Yoosee
        if not self._running:
            return
        threading.Thread(
            target=self._ptz,
            args=(command,),
            name="ptz",
            daemon=True,
        ).start()

    def _ptz(self, command):
        try:
            self._send(
                f"SET_PARAMETER {self.base_url} RTSP/1.0",
                [f"Content-type: ptzCmd: {command}"],
            )
        except OSError:
            pass  # sem conexao: o laco principal ja reconecta
