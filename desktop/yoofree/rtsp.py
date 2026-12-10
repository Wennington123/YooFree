"""Cliente RTSP minimo para cameras Yoosee/GW.

Essas cameras NAO falam RTSP padrao: o DESCRIBE responde 400 quando o cliente
manda Authorization, entao players prontos (VLC/ffmpeg/GStreamer) nao leem o
SDP. Mas SETUP + PLAY funcionam sem autenticacao. Aqui fazemos so o necessario.

Paridade com o cliente Android (app/.../rtsp/RtspClient.kt):
- keepalive (GET_PARAMETER) a cada 10s: a HIipCamera derruba a sessao em ~15-20s
  sem ping, mesmo com video chegando;
- Digest auth (RFC 2617) quando a camera responde 401 e ha senha configurada;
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


class RtspFatal(Exception):
    """Erro que nao adianta repetir (senha errada, caminho inexistente...)."""

    def __init__(self, msg, kind=FATAL):
        super().__init__(msg)
        self.kind = kind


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
        return base64.b64decode(text + "=" * (-len(text) % 4))
    except ValueError:
        return b""


def _parse_sdp(sdp, base):
    """Extrai da primeira midia de video: codec, payload type, control e sprop."""
    video = None
    for line in sdp.splitlines():
        line = line.strip()
        if line.startswith("m="):
            if video is not None:
                break
            parts = line.split()
            if parts[0] == "m=video" and len(parts) > 3 and parts[3].isdigit():
                video = {"pt": int(parts[3]), "enc": "", "control": "", "fmtp": {}}
        elif video is not None and line.startswith("a="):
            key, _, val = line[2:].partition(":")
            pt, _, rest = val.partition(" ")
            if key == "rtpmap" and pt == str(video["pt"]):
                video["enc"] = rest.split("/")[0].strip().upper()
            elif key == "fmtp" and pt == str(video["pt"]):
                for kv in rest.split(";"):
                    k, _, v = kv.strip().partition("=")
                    video["fmtp"][k.lower()] = v.strip()
            elif key == "control":
                video["control"] = val.strip()
    if video is None:
        raise RtspFatal("A câmera não anunciou vídeo no SDP")

    codec = {"H264": "h264", "H265": "hevc", "HEVC": "hevc"}.get(video["enc"])
    if codec is None:
        raise RtspFatal(f"Codec de vídeo não suportado: {video['enc'][:16] or '?'}")
    fmtp = video["fmtp"]
    if codec == "h264":
        sprop = [_b64(p) for p in fmtp.get("sprop-parameter-sets", "").split(",") if p]
    else:
        sprop = [_b64(fmtp[k]) for k in ("sprop-vps", "sprop-sps", "sprop-pps") if fmtp.get(k)]

    control = video["control"]
    if not control or control == "*":
        control = base
    elif not control.lower().startswith("rtsp://"):
        control = base.rstrip("/") + "/" + control
    return codec, video["pt"], control, [s for s in sprop if s]


def _parse_challenge(header):
    """Transforma 'Digest realm="x", nonce="y", qop="auth"' em dict."""
    return {
        m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3))
        for m in re.finditer(r'(\w+)=(?:"([^"]*)"|([^,\s]+))', header or "")
    }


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
    """Conecta, recebe video HEVC e manda PTZ, tudo em sockets crus."""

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
        self.path = (path or DEFAULT_PATHS[profile]).strip().lstrip("/")
        self.codec = "hevc"  # o perfil rtsp troca conforme o SDP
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
        self._auth_nc = 0
        self._cnonce = secrets.token_hex(16)
        # usados so pelo perfil rtsp; os padroes mantem o fluxo Yoosee igual
        self._channel = 0
        self._pt = None
        self._sprop = []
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
                self._close_socket()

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

    def _connect_and_stream(self):
        self._emit(CONNECTING, f"Conectando a {self.host}…")
        s = socket.socket()
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        s.settimeout(CONNECT_TIMEOUT)
        self._sock = s  # antes do connect: o stop() consegue fechar
        if not self._running:
            return
        s.connect((self.host, self.port))
        s.settimeout(5)
        self._input = s.makefile("rb", buffering=0)
        self._output = s.makefile("wb", buffering=0)
        self._session = ""
        self._first_ts = None
        self._depack = HevcDepacketizer()
        # nonce de conexao anterior nao vale: comeca sem Authorization
        self._auth_challenge = None
        self._auth_nc = 0
        self._auth_pending = False

        if self.profile == PROFILE_RTSP:
            self._setup_rtsp()
            self._stream_loop()
            return

        self.on_codec("hevc")
        resp = self._request(
            f"SETUP {self.base_url}/track1 RTSP/1.0",
            [f"User-Agent: {UA}", "Transport: RTP/AVP/TCP;unicast;interleaved=0-1"],
        )
        code = _status(resp)  # vazio = conexao fechada -> reconecta
        if code == 401:
            # Digest ja foi tentado uma vez em _request: nao repetir
            if self.password:
                raise RtspFatal("Senha incorreta (a câmera recusou)", AUTH_FAILED)
            raise RtspFatal("A câmera pede senha", NEED_PASSWORD)
        if code == 404:
            raise RtspFatal("Caminho não encontrado (404)", NOT_FOUND)
        if code != 200:
            raise RuntimeError(f"SETUP falhou (codigo {code})")
        m = re.search(r"Session:\s*([0-9a-zA-Z]+)", resp)
        self._session = m.group(1) if m else ""

        # a camera pode nao devolver resposta textual ao PLAY e ja mandar frame
        self._send(f"PLAY {self.base_url} RTSP/1.0", [f"User-Agent: {UA}"])
        self._emit(CONNECTING, "Aguardando vídeo HEVC…")
        self._stream_loop()

    # ------------------------------------------------- perfil rtsp (XMEye)

    def _setup_rtsp(self):
        """OPTIONS -> DESCRIBE -> SETUP -> PLAY, com Digest quando pedido."""
        if not self.path.isascii() or any(c.isspace() for c in self.path):
            raise RtspFatal("Caminho RTSP com caracteres inválidos")
        self._ka_401 = 0
        url = self.base_url

        resp, _ = self._request_rtsp("OPTIONS", url)
        if "GET_PARAMETER" not in _header(resp, "Public").upper():
            self._ka_method = "OPTIONS"

        resp, body = self._request_rtsp("DESCRIBE", url, ["Accept: application/sdp"])
        base = _header(resp, "Content-Base") or _header(resp, "Content-Location") or url
        codec, self._pt, control, self._sprop = _parse_sdp(
            body.decode("utf-8", "replace"), base
        )
        self.codec = codec
        self._depack = H264Depacketizer() if codec == "h264" else HevcDepacketizer()
        self.on_codec(codec)

        resp, _ = self._request_rtsp(
            "SETUP", control, ["Transport: RTP/AVP/TCP;unicast;interleaved=0-1"]
        )
        m = re.search(r"Session:\s*([^;\s]+)", resp, re.I)
        self._session = m.group(1) if m else ""
        m = re.search(r"interleaved=(\d+)", _header(resp, "Transport"))
        self._channel = int(m.group(1)) if m else 0

        self._ka_url = base
        self._request_rtsp("PLAY", base, ["Range: npt=0.000-"])
        name = "H.264" if codec == "h264" else "H.265"
        self._emit(CONNECTING, f"Aguardando vídeo {name}…")

    def _request_rtsp(self, method, url, headers=()):
        """Request com resposta completa; 401 vira no maximo 1 tentativa com senha."""
        line = f"{method} {url} RTSP/1.0"
        headers = [f"User-Agent: {UA}", *headers]
        self._send(line, headers)
        resp, body = self._read_response()
        code = self._verdict(resp)
        if code == 401 and self._auth_challenge is None:
            if not self.password:
                raise RtspFatal("A câmera pede senha", NEED_PASSWORD)
            m = re.search(r"^WWW-Authenticate:\s*(Digest\s.*?)\r?$", resp, re.I | re.M)
            if not m:
                raise RtspFatal("A câmera pede um tipo de autenticacao não suportado")
            self._auth_challenge = _parse_challenge(m.group(1))
            self._send(line, headers)
            resp, body = self._read_response()
            code = self._verdict(resp)
        if code in (401, 403):
            # 403: alguns firmwares respondem assim com a conta bloqueada
            raise RtspFatal(
                "Senha incorreta (a câmera recusou). Não vou repetir para não "
                "bloquear a conta",
                AUTH_FAILED,
            )
        if code == 404:
            raise RtspFatal("Caminho RTSP não encontrado (404)", NOT_FOUND)
        if code >= 500:
            # camera ocupada/reiniciando: vale tentar de novo depois
            raise ConnectionError(f"a câmera respondeu {code} ao {method}")
        if code != 200:
            raise RtspFatal(f"A câmera recusou o {method} (codigo {code})")
        return resp, body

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
        if code != 401:
            self._ka_401 = 0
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
            self._output.write(("\r\n".join(parts) + "\r\n\r\n").encode("ascii"))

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

    def _request(self, line, headers):
        """Request do perfil Yoosee: 401 vira no maximo 1 tentativa com senha."""
        self._send(line, headers)
        resp = self._read_header()
        if " 401 " in resp and self.password and self._auth_challenge is None:
            m = re.search(r"WWW-Authenticate:\s*(.+)", resp)
            if m:
                self._auth_challenge = _parse_challenge(m.group(1))
                self._emit(CONNECTING, "Autenticando (Digest)…")
                self._send(line, headers)
                resp = self._read_header()
        if resp:
            self._verdict(resp)
        return resp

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
                    length = (data[off + 2] << 8) | data[off + 3]
                    if off + 4 + length > n:
                        break
                    if data[off + 1] == self._channel:
                        self._handle_rtp(data[off + 4:off + 4 + length])
                    off += 4 + length
                else:
                    # resposta RTSP textual (ex.: do PLAY/keepalive) — pula o cabecalho
                    end = data.find(b"\r\n\r\n", off)
                    if end < 0:
                        break
                    if self.profile == PROFILE_RTSP:
                        # perfil rtsp: pula tambem o corpo e confere o status
                        head = data[off:end + 4].decode("ascii", "replace")
                        length = _header(head, "Content-Length")
                        body = int(length) if length.isdigit() else 0
                        if end + 4 + body > n:
                            break
                        self._on_rtsp_reply(head)
                        off = end + 4 + body
                        continue
                    off = end + 4
            pending = data[off:]

    def _handle_rtp(self, pkt):
        if len(pkt) < 12:
            return
        b0 = pkt[0]
        if (b0 >> 6) != 2:
            return
        if self._pt is not None and (pkt[1] & 0x7F) != self._pt:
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

        au = self._depack.on_rtp_payload(pkt[header:], marker, ts)
        if au is None:
            return
        if self._first_ts is None:
            self._first_ts = au.rtp_ts
        delta = (au.rtp_ts - self._first_ts) & 0xFFFFFFFF
        pts_us = delta * 1_000_000 // RTP_CLOCK
        nals = au.nals
        # parametros (SPS/PPS...) que so vieram no SDP entram antes do keyframe
        if self._sprop and self._depack.is_keyframe(nals) and not any(
            self._depack.nal_type(x) in self._depack.PARAM_TYPES for x in nals
        ):
            nals = self._sprop + nals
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
