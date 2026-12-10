"""Cliente DVRIP/Sofia (Xiongmai/XMEye/NetSurveillance, TCP 34567): sessao.

Login (1000, hash sofia), keepalive, logout (1001) e o enquadramento do
protocolo (header binario de 20 bytes + JSON). PTZ em dvrip_ptz.py e
gravacoes do cartao SD em dvrip_records.py usam esta sessao.

Regra da conta (a mesma do RTSP, ver rtsp.py): o firmware XM bloqueia a conta
apos poucas tentativas erradas, entao
- login() so roda quando chamado; nao ha reconexao nem novo login automatico;
- uma senha recusada nunca e reenviada: a instancia fica terminal (um novo
  login() levanta erro sem tocar a rede) e a combinacao host/porta/usuario/
  senha recusada fica bloqueada no processo (impressao HMAC em memoria);
- conexao que cai depois do pedido de login e antes do veredito tambem deixa
  a instancia terminal (AUTH_UNKNOWN): a camera pode ter contado a falha;
- a senha nao fica guardada (so o hash sofia, que vale como senha: nunca vai
  para log, excecao, status ou arquivo). Mensagens de erro sao fixas.

Estados (on_state(kind, msg) e DvripError.kind) reusam as constantes de
rtsp.py quando o significado e o mesmo, para a UI tratar os dois iguais.
Kind em DVRIP_AUTH_KINDS = a camera recusou a credencial: a UI deve marcar
cam.auth_failed (vale tambem para o RTSP, mesma conta). Antes de login(), a
UI confere cam.auth_failed.

Todos os metodos bloqueiam (rede): chamar fora da thread da UI. on_state roda
na thread que causou a mudanca (a que chamou, ou "dvrip-ka-<nome>"), nunca
com lock interno preso; mesmo assim a UI so deve repassar via sinal Qt
enfileirado (como no RtspClient). Uma DvripSession por camera, compartilhada
por PTZ e gravacoes; logins simultaneos com a mesma senha nao comprovada sao
recusados sem tocar a rede.

Codigos de retorno: tabela 6.1 e numeros de mensagem: tabela 6.2 do
"Xiongmai DVR interface protocol V1.0.0" (doc/ do python-dvr). Excecao: o
keepalive usa 1006 como o python-dvr (o documento diz 1005 para o pedido).

Partes portadas de OpenIPC/python-dvr (sofia_hash, layout do header, corpo
do login/keepalive), sob a licenca MIT:

    MIT License

    Copyright (c) 2017 Eliot Kent Woodrich

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import socket
import struct
import threading

from .rtsp import AUTH_FAILED, CONNECTING, FATAL, NEED_PASSWORD

DEFAULT_PORT = 34567
PROFILE_DVRIP = "dvrip"  # tipo de camera "XMEye / iCSee" (video ao vivo pela 34567)
CONNECT_TIMEOUT = 4
REPLY_TIMEOUT = 6
LOGOUT_TIMEOUT = 1.5

HEADER = struct.Struct("<BBBBIIBBHI")  # head ver res res session seq chan endflag msgid len
HEAD_FLAG = 0xFF
MAX_JSON = 256 * 1024
MAX_UNSOLICITED = 8
ALIVE_MIN, ALIVE_MAX, ALIVE_DEFAULT = 5, 60, 20

MSG_LOGIN = 1000
MSG_LOGOUT = 1001
MSG_KEEPALIVE = 1006
MSG_SYSINFO = 1020
MSG_PTZ = 1400
MSG_MONITOR = 1410
MSG_MONITOR_DATA = 1412
MSG_MONITOR_CLAIM = 1413
MSG_PLAY = 1420
MSG_PLAY_DATA = 1422
MSG_PLAY_EOF = 1423
MSG_PLAY_CLAIM = 1424
MSG_DOWNLOAD_DATA = 1426
MSG_FILE_QUERY = 1440

# estados proprios (os demais vem de rtsp.py: CONNECTING, AUTH_FAILED,
# NEED_PASSWORD, FATAL)
LOGGED_IN = "logged_in"
OFFLINE = "offline"                      # rede/timeout/sessao perdida
CLOSED = "closed"                        # logout feito
USER_NOT_FOUND = "user_not_found"
ACCOUNT_LOCKED = "account_locked"
AUTH_UNKNOWN = "auth_unknown"            # caiu/resposta invalida no meio do login
LOGIN_BUSY = "login_busy"                # outro login com a mesma senha em curso (rede intocada)
ALREADY_LOGGED_IN = "already_logged_in"
PERMISSION_DENIED = "permission_denied"
UNSUPPORTED = "unsupported"
NO_SD_CARD = "no_sd_card"

# credencial recusada: a UI marca cam.auth_failed (mesma conta do RTSP)
DVRIP_AUTH_KINDS = (AUTH_FAILED, USER_NOT_FOUND, ACCOUNT_LOCKED)
# instancia terminal: login() de novo levanta sem tocar a rede
DVRIP_TERMINAL_KINDS = DVRIP_AUTH_KINDS + (AUTH_UNKNOWN,)

RET_OK = (100, 150)
# usuario ja logado / conta em uso: a camera nao aceita outra sessao agora
RET_BUSY = (104, 207, 212)

# tabela 6.1 do protocolo (116 em branco no documento)
RET_TEXT = {
    100: "OK",
    101: "erro desconhecido",
    102: "versao não suportada",
    103: "pedido inválido",
    104: "usuário ja logado",
    105: "usuário não logado",
    106: "usuário ou senha incorretos",
    107: "sem permissao",
    108: "tempo esgotado",
    109: "busca falhou, arquivo não encontrado",
    110: "busca ok, todos os arquivos",
    111: "busca ok, parte dos arquivos",
    112: "usuário ja existe",
    113: "usuário não existe",
    114: "grupo ja existe",
    115: "grupo não existe",
    117: "formato de mensagem inválido",
    118: "protocolo PTZ não configurado",
    119: "nenhum arquivo encontrado",
    120: "configuracao habilitada",
    121: "canal digital não conectado",
    150: "ok, reinicio necessario",
    202: "usuário não logado",
    203: "senha incorreta",
    204: "usuário inválido",
    205: "usuário bloqueado",
    206: "usuário na lista negra",
    207: "usuário ja logado",
    208: "entrada invalida",
    209: "indice duplicado",
    210: "objeto não existe",
    211: "objeto não existe",
    212: "conta em uso",
    213: "fora do escopo permitido",
    214: "senha invalida",
    215: "senhas não conferem",
    216: "conta reservada",
    502: "comando inválido",
    503: "conversa ja aberta",
    504: "conversa não aberta",
    511: "atualizacao ja iniciada",
    512: "atualizacao não iniciada",
    513: "dados de atualizacao inválidos",
    514: "falha na atualizacao",
    515: "atualizacao concluida",
    521: "falha ao restaurar padrão",
    522: "reinicio do dispositivo necessario",
    523: "configuracao padrão invalida",
    602: "reinicio do aplicativo necessario",
    603: "reinicio do sistema necessario",
    604: "erro ao gravar arquivo",
    605: "recurso não suportado",
    606: "verificacao falhou",
    607: "configuracao não existe",
    608: "erro ao ler configuracao",
}

LOGIN_RET_KIND = {
    106: AUTH_FAILED,
    203: AUTH_FAILED,
    113: USER_NOT_FOUND,
    204: USER_NOT_FOUND,
    205: ACCOUNT_LOCKED,
    206: ACCOUNT_LOCKED,
    104: ALREADY_LOGGED_IN,
    207: ALREADY_LOGGED_IN,
    212: ALREADY_LOGGED_IN,  # conta em uso: limite de sessoes, nao e veredito da senha
    107: PERMISSION_DENIED,
}

MESSAGES = {
    NEED_PASSWORD: "A câmera exige senha (DVRIP)",
    AUTH_FAILED: "Senha recusada pela câmera (DVRIP). Ela não será reenviada",
    USER_NOT_FOUND: "Usuário inexistente ou inválido na câmera (DVRIP)",
    ACCOUNT_LOCKED: "Conta bloqueada pela câmera. Aguarde antes de tentar de novo",
    AUTH_UNKNOWN: "O login não teve resposta valida. Para não arriscar bloquear "
                  "a conta, confira a senha e conecte de novo manualmente",
    LOGIN_BUSY: "Ja ha um login DVRIP em andamento com esta conta",
    ALREADY_LOGGED_IN: "A câmera recusou mais uma sessão com este usuário (limite de "
                       "conexões simultâneas). A senha não foi recusada",
    PERMISSION_DENIED: "Usuário sem permissao para esta operacao",
    OFFLINE: "Sem conexão com a câmera (DVRIP)",
    CLOSED: "Sessao DVRIP encerrada",
    FATAL: "Resposta DVRIP invalida",
    UNSUPPORTED: "A câmera não suporta este recurso",
    NO_SD_CARD: "Câmera sem cartao SD",
}

# impressoes de credenciais recusadas neste processo (chave aleatoria por
# processo; nada vai a disco)
_PROC_KEY = secrets.token_bytes(32)
_REJECTED = set()
_PENDING = set()  # login em andamento (senha ainda sem veredito)
_UNCERTAIN = set()  # ultimo login caiu sem veredito (AUTH_UNKNOWN)
_REJECTED_LOCK = threading.Lock()


class DvripError(Exception):
    """kind: um dos estados acima; ret: codigo da camera (ou None)."""

    def __init__(self, kind, msg=None, ret=None):
        super().__init__(msg or MESSAGES.get(kind, "Erro DVRIP"))
        self.kind = kind
        self.ret = ret


def sofia_hash(password):
    md5 = hashlib.md5(password.encode("utf-8")).digest()
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    return "".join(chars[(a + b) % 62] for a, b in zip(md5[::2], md5[1::2]))


def ret_text(ret):
    return RET_TEXT.get(ret, "codigo desconhecido")


def _fingerprint(host, port, user, pw_hash):
    msg = "\0".join((host, str(port), user, pw_hash)).encode("utf-8")
    return hmac.new(_PROC_KEY, msg, hashlib.sha256).digest()


# ------------------------------------------------------------------ fio


def pack_packet(session_id, seq, msgid, body):
    data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    data += b"\x0a\x00"
    return HEADER.pack(HEAD_FLAG, 0, 0, 0, session_id, seq, 0, 0, msgid, len(data)) + data


def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(min(n - len(buf), 65536))
        if not chunk:
            raise ConnectionError("conexão fechada pela câmera")
        buf += chunk
    return bytes(buf)


class Packet:
    __slots__ = ("msgid", "end_flag", "session_id", "data")

    def __init__(self, msgid, end_flag, session_id, data):
        self.msgid = msgid
        self.end_flag = end_flag
        self.session_id = session_id
        self.data = data


def read_packet(sock, max_len):
    """Le um pacote; DvripError(FATAL) se o header for invalido ou grande."""
    head, _ver, _r1, _r2, sid, _seq, _chan, end, msgid, length = HEADER.unpack(
        recv_exact(sock, HEADER.size)
    )
    if head != HEAD_FLAG:
        raise DvripError(FATAL, "Resposta DVRIP invalida (header)")
    if length > max_len:
        raise DvripError(FATAL, "Resposta DVRIP grande demais")
    data = recv_exact(sock, length) if length else b""
    return Packet(msgid, end, sid, data)


def decode_json(data):
    raw = bytes(data).rstrip(b"\x00\n\r ")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    try:
        obj = json.loads(text, strict=False)
    except (ValueError, RecursionError):
        raise DvripError(FATAL, "JSON inválido da câmera") from None
    if not isinstance(obj, dict):
        raise DvripError(FATAL, "JSON inválido da câmera")
    return obj


def reply_ret(reply):
    ret = reply.get("Ret")
    if isinstance(ret, bool):
        return None
    if isinstance(ret, int):
        return ret
    if isinstance(ret, str) and ret.strip().isdigit() and len(ret) < 8:
        return int(ret)
    return None


def int_field(value):
    """Inteiro >= 0 vindo da camera (int ou string "0x..."/decimal)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 <= value < 2**63 else None
    if isinstance(value, str) and 0 < len(value) <= 20:
        try:
            v = int(value.strip(), 0)
        except ValueError:
            return None
        return v if 0 <= v < 2**63 else None
    return None


def _parse_session_id(value):
    """SessionID vem como string hex ("0x0000000B"); 0 ou lixo = invalido."""
    if not isinstance(value, str) or not 0 < len(value) <= 10:
        return None
    try:
        v = int(value.strip(), 16)
    except ValueError:
        return None
    return v if 0 < v < 2**32 else None


def close_socket(sock):
    """shutdown antes do close: acorda um recv bloqueado em outra thread."""
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


def net_reason(e):
    if isinstance(e, socket.timeout):
        return "Sem resposta da câmera (DVRIP)"
    if isinstance(e, ConnectionRefusedError):
        return "Câmera fora do ar ou sem DVRIP (conexão recusada)"
    if isinstance(e, ConnectionError):
        return "Conexão DVRIP caiu"
    return "Sem conexão com a câmera (DVRIP)"


# ---------------------------------------------------------------- sessao


class DvripSession:
    """Uma sessao de controle (socket principal) com uma camera."""

    def __init__(self, host, password, user="admin", port=DEFAULT_PORT, on_state=None, name="",
                 allow_empty=False):
        self.host = str(host)
        self.port = int(port or DEFAULT_PORT)
        self.user = user or "admin"
        self.name = name or self.host
        self.on_state = on_state or (lambda kind, msg: None)
        # senha vazia (Xiongmai de fabrica) so com allow_empty: escolha explicita do usuario
        has_pw = bool(password) or (allow_empty and password == "")
        self._pw_hash = sofia_hash(password) if has_pw else None
        self._fp = _fingerprint(self.host, self.port, self.user, self._pw_hash) if has_pw else None
        self._sock = None
        self._seq = 0
        self._sid = 0
        self._io_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._terminal = None
        self._ka_stop = threading.Event()
        self._ka_thread = None
        self._close_hooks = []
        self._streaming = False  # socket principal entregue ao leitor de midia
        self.alive_interval = ALIVE_DEFAULT
        self.device_type = ""
        self.channels = 1
        self.state = CLOSED

    # ------------------------------------------------------------ publico

    @property
    def logged_in(self):
        return self.state == LOGGED_IN and self._sock is not None

    @property
    def session_id(self):
        return self._sid

    def login(self, timeout=CONNECT_TIMEOUT):
        """Abre o socket e faz um unico login. Levanta DvripError.

        Senha recusada / resposta incerta: instancia terminal, nunca reenvia.
        """
        with self._state_lock:
            if self._terminal is not None:
                raise DvripError(self._terminal)
            if self._sock is not None:
                return
        if self._pw_hash is None:
            self._set_state(NEED_PASSWORD)
            raise DvripError(NEED_PASSWORD)
        with _REJECTED_LOCK:
            rejected = self._fp in _REJECTED
            busy = self._fp in _PENDING
            if not rejected and not busy:
                _PENDING.add(self._fp)
        if rejected:
            self._make_terminal(AUTH_FAILED)
            raise DvripError(AUTH_FAILED)
        if busy:
            # outra instancia esta testando a mesma senha agora: nao duplica
            # (nada foi enviado, entao nao e terminal)
            raise DvripError(LOGIN_BUSY)
        try:
            self._login_once(timeout)
        finally:
            with _REJECTED_LOCK:
                _PENDING.discard(self._fp)

    def _login_once(self, timeout):
        self._set_state(CONNECTING, "Conectando (DVRIP)")
        try:
            sock = socket.create_connection((self.host, self.port), timeout=timeout)
            sock.settimeout(REPLY_TIMEOUT)
        except OSError as e:
            self._set_state(OFFLINE, net_reason(e))
            raise DvripError(OFFLINE, net_reason(e)) from None

        body = {
            "EncryptType": "MD5",
            "LoginType": "DVRIP-Web",
            "PassWord": self._pw_hash,
            "UserName": self.user,
        }
        with self._io_lock:
            self._sock = sock
            self._seq = 0
            self._sid = 0
            try:
                reply = self._exchange(MSG_LOGIN, body, (MSG_LOGIN, MSG_LOGIN + 1))
            except (OSError, DvripError):
                self._close_sock()
                reply = None
        if reply is None:
            self._make_terminal(AUTH_UNKNOWN)
            raise DvripError(AUTH_UNKNOWN)

        ret = reply_ret(reply)
        if ret == 100:
            sid = _parse_session_id(reply.get("SessionID"))
            if sid is None:
                self._close_sock_locked()
                self._make_terminal(AUTH_UNKNOWN)
                raise DvripError(AUTH_UNKNOWN, ret=ret)
            self._sid = sid
            with _REJECTED_LOCK:
                _UNCERTAIN.discard(self._fp)
            alive = int_field(reply.get("AliveInterval"))
            self.alive_interval = min(ALIVE_MAX, max(ALIVE_MIN, alive or ALIVE_DEFAULT))
            dev = reply.get("DeviceType") or reply.get("DeviceType ")
            self.device_type = dev[:16] if isinstance(dev, str) else ""
            chn = int_field(reply.get("ChannelNum"))
            self.channels = chn if chn and chn <= 256 else 1
            self._set_state(LOGGED_IN, "Conectado (DVRIP)")
            self._start_keepalive()
            return

        self._close_sock_locked()
        kind = LOGIN_RET_KIND.get(ret, AUTH_UNKNOWN)
        if kind in DVRIP_AUTH_KINDS:
            with _REJECTED_LOCK:
                _REJECTED.add(self._fp)
        if kind in DVRIP_TERMINAL_KINDS:
            self._make_terminal(kind, ret)
        else:
            self._set_state(kind)
        raise DvripError(kind, ret=ret)

    def request(self, msgid, body, timeout=REPLY_TIMEOUT):
        """Pedido JSON no socket principal; devolve o dict da resposta.

        Erro de rede/protocolo derruba a sessao (OFFLINE) sem reconectar.
        """
        body = dict(body)
        body.setdefault("SessionID", "0x%08X" % self._sid)
        with self._io_lock:
            if self._streaming:
                # leria midia no lugar da resposta: recusa sem derrubar a sessao
                raise DvripError(OFFLINE, "Socket DVRIP ocupado com o vídeo")
            if self._sock is None or self.state != LOGGED_IN:
                raise DvripError(OFFLINE, "Sem sessão DVRIP ativa")
            try:
                self._sock.settimeout(timeout)
                return self._exchange(msgid, body, (msgid, msgid + 1))
            except OSError as e:
                reason = net_reason(e)
            except DvripError as e:
                reason = str(e)
            emit = self._lose()
        if emit:
            self._set_state(OFFLINE, reason)
        raise DvripError(OFFLINE, reason)

    def open_data_socket(self, timeout=CONNECT_TIMEOUT):
        """Socket extra para dados (reproducao). Nao faz login: o claim leva
        so o SessionID desta sessao."""
        if not self.logged_in:
            raise DvripError(OFFLINE, "Sem sessão DVRIP ativa")
        try:
            return socket.create_connection((self.host, self.port), timeout=timeout)
        except OSError as e:
            raise DvripError(OFFLINE, net_reason(e)) from None

    def stream_on_main(self):
        """Entrega o socket principal ao leitor de midia (modo do python-dvr:
        claim, start e video no socket autenticado). O keepalive da sessao
        para (ele leria midia como resposta); quem le manda o keepalive com
        send_nowait() e descarta o 1007. request() passa a recusar."""
        self._ka_stop.set()
        self._join_keepalive()
        with self._io_lock:
            if self._sock is None or self.state != LOGGED_IN:
                raise DvripError(OFFLINE, "Sem sessão DVRIP ativa")
            self._streaming = True
            return self._sock

    def end_stream(self):
        """Devolve o socket principal a sessao (start recusado, sem midia)."""
        with self._io_lock:
            self._streaming = False
            live = self._sock is not None and self.state == LOGGED_IN
        if live:
            self._start_keepalive()

    def send_nowait(self, msgid, body):
        """Envia sem ler resposta (keepalive/stop no modo stream_on_main)."""
        body = dict(body)
        body.setdefault("SessionID", "0x%08X" % self._sid)
        with self._io_lock:
            if self._sock is None or self.state != LOGGED_IN:
                raise DvripError(OFFLINE, "Sem sessão DVRIP ativa")
            try:
                self._sock.sendall(self._packet(msgid, body))
            except OSError as e:
                raise DvripError(OFFLINE, net_reason(e)) from None

    def add_close_hook(self, fn):
        """fn() roda no logout, antes de fechar (ex.: parar PTZ em movimento)."""
        self._close_hooks.append(fn)

    def logout(self):
        """Para hooks (PTZ), manda 1001 (best-effort) e fecha. Idempotente."""
        for fn in list(self._close_hooks):
            try:
                fn()
            except Exception:  # noqa: BLE001  (fechar sempre)
                pass
        self._ka_stop.set()
        with self._io_lock:
            sock = self._sock
            if sock is not None and self.state == LOGGED_IN:
                try:
                    sock.settimeout(LOGOUT_TIMEOUT)
                    sock.sendall(self._packet(MSG_LOGOUT, {"Name": "", "SessionID": "0x%08X" % self._sid}))
                    read_packet(sock, MAX_JSON)
                except (OSError, DvripError):
                    pass
            self._close_sock()
        self._join_keepalive()
        if self.state not in DVRIP_TERMINAL_KINDS:
            self._set_state(CLOSED)

    close = logout

    # ------------------------------------------------------------ interno

    def _packet(self, msgid, body):
        pkt = pack_packet(self._sid, self._seq, msgid, body)
        self._seq = (self._seq + 1) & 0xFFFFFFFF
        return pkt

    def _exchange(self, msgid, body, accept):
        """Envia e le ate a resposta (chamar com _io_lock)."""
        self._sock.sendall(self._packet(msgid, body))
        for _ in range(MAX_UNSOLICITED + 1):
            pkt = read_packet(self._sock, MAX_JSON)
            if pkt.msgid in accept:
                return decode_json(pkt.data)
        raise DvripError(FATAL, "Câmera não respondeu ao pedido DVRIP")

    def _close_sock(self):
        sock, self._sock = self._sock, None
        if sock is not None:
            close_socket(sock)

    def _close_sock_locked(self):
        with self._io_lock:
            self._close_sock()

    def _lose(self):
        """Fecha (com _io_lock); True se quem chamou deve emitir OFFLINE fora
        do lock. Nao reconecta: a UI decide."""
        was_live = self.state == LOGGED_IN
        self._close_sock()
        self._ka_stop.set()
        if was_live:
            self.state = OFFLINE
        return was_live

    def last_login_uncertain(self):
        """True se o ultimo login com esta credencial (outra instancia) ficou
        sem veredito: quem esperou por ele (LOGIN_BUSY) nao deve reenviar."""
        with _REJECTED_LOCK:
            return self._fp is not None and self._fp in _UNCERTAIN

    def _make_terminal(self, kind, ret=None):
        if kind == AUTH_UNKNOWN and self._fp is not None:
            with _REJECTED_LOCK:
                _UNCERTAIN.add(self._fp)
        with self._state_lock:
            self._terminal = kind
            self._pw_hash = None
        self._set_state(kind)

    def _set_state(self, kind, msg=None):
        self.state = kind
        try:
            self.on_state(kind, msg or MESSAGES.get(kind, ""))
        except Exception:  # noqa: BLE001  (callback da UI nao derruba a sessao)
            pass

    def _start_keepalive(self):
        self._ka_stop = threading.Event()
        self._ka_thread = threading.Thread(
            target=self._keepalive_loop,
            args=(self._ka_stop,),
            name=f"dvrip-ka-{self.name}",
            daemon=True,
        )
        self._ka_thread.start()

    def _join_keepalive(self):
        t = self._ka_thread
        if t is not None and t is not threading.current_thread():
            t.join(REPLY_TIMEOUT + 1)

    def _keepalive_loop(self, stop):
        period = max(3, self.alive_interval * 3 // 4)
        while not stop.wait(period):
            try:
                reply = self.request(MSG_KEEPALIVE, {"Name": "KeepAlive"})
            except DvripError:
                return
            if reply_ret(reply) not in RET_OK:
                with self._io_lock:
                    emit = self._lose()
                if emit:
                    self._set_state(OFFLINE, "Sessao DVRIP expirou")
                return
