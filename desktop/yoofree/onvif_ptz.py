"""PTZ ONVIF (SOAP 1.2) para cameras cujo RTSP SET_PARAMETER responde 200 mas
nao move (issue #31, firmware 40.01.27). Port do OnvifPtz.kt do Android.

O firmware 40.01.27 aceita `ContinuousMove` em http://IP:5000/onvif/ptz_service;
Stop/GetStatus nao existem e a camera costuma fechar a conexao sem resposta.
Tudo roda numa thread daemon propria: a UI nunca espera HTTP. Falha de rede
cai no fallback RTSP do VideoSession.
"""

import base64
import hashlib
import queue
import re
import socket
import threading
import urllib.error
import urllib.request
from urllib.parse import urlsplit

MOVE_ACTION = "http://www.onvif.org/ver20/ptz/wsdl/ContinuousMove"
STOP_ACTION = "http://www.onvif.org/ver20/ptz/wsdl/Stop"
GET_PROFILES_ACTION = "http://www.onvif.org/ver10/media/wsdl/GetProfiles"
SOAP_HEAD = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"><s:Body>'
)
SOAP_TAIL = "</s:Body></s:Envelope>"
GET_PROFILES_BODY = (
    SOAP_HEAD
    + '<trt:GetProfiles xmlns:trt="http://www.onvif.org/ver10/media/wsdl" '
      'xmlns:tt="http://www.onvif.org/ver10/schema"/>'
    + SOAP_TAIL
)
TIMEOUT = 1.5
MAX_BODY = 65536


def _md5(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()


class OnvifPtz:
    def __init__(self, host, username="admin", password="", port=5000):
        self.host = host
        self.username = username or "admin"
        self.password = password or ""
        self.port = port
        self.ptz_url = f"http://{host}:{port}/onvif/ptz_service"
        self.media_url = f"http://{host}:{port}/onvif/media_service"
        self.token = "IPCProfilesToken0"
        self.available = False
        self._closed = False
        self._q = queue.Queue()
        self._thread = threading.Thread(
            target=self._worker, name="onvif-ptz", daemon=True
        )
        self._thread.start()

    def _worker(self):
        while True:
            task = self._q.get()
            if task is None:
                return
            try:
                task()
            except Exception:  # noqa: BLE001 - PTZ nunca pode derrubar o app
                pass

    def _submit(self, fn):
        if not self._closed:
            self._q.put(fn)

    def probe(self, on_done=None):
        def task():
            ok = self._probe()
            self.available = ok
            if on_done is not None:
                try:
                    on_done(ok)
                except Exception:  # noqa: BLE001
                    pass
        self._submit(task)

    def shutdown(self):
        self._closed = True
        self.available = False
        self._q.put(None)

    def _probe(self):
        ok = False
        reachable = False
        for url in (self.media_url, self.ptz_url):
            try:
                code, body, _ = self._soap(url, GET_PROFILES_ACTION, GET_PROFILES_BODY)
                reachable = True
                if 200 <= code < 300:
                    m = re.search(
                        r"<(?:[\w.-]+:)?ProfileToken>([^<]+)</(?:[\w.-]+:)?ProfileToken>",
                        body,
                    )
                    if m:
                        self.token = m.group(1).strip()
                    ok = True
                    break
            except ConnectionRefusedError:
                pass
            except (TimeoutError, socket.timeout):
                reachable = True
            except OSError:
                # firmware fechou a conexao num metodo que nao suporta: o
                # servico PTZ pode existir mesmo assim (issue #31).
                reachable = True
        if not ok and reachable:
            ok = True
        return ok

    def send(self, command, on_fail=None):
        def task():
            if not self._send_sync(command) and on_fail is not None:
                try:
                    on_fail()
                except Exception:  # noqa: BLE001
                    pass
        self._submit(task)

    def _send_sync(self, command):
        if command in ("LEFT", "RIGHT", "UP", "DOWN", "ZOOM_IN", "ZOOM_OUT"):
            body = self._move_body(command)
            action = MOVE_ACTION
        elif command in ("STOP", "ZOOM_STOP"):
            body = self._stop_body()
            action = STOP_ACTION
        else:
            return True
        try:
            code, _, _ = self._soap(self.ptz_url, action, body)
            return 200 <= code < 300
        except ConnectionRefusedError:
            return False
        except (TimeoutError, socket.timeout):
            # A camera as vezes executa o movimento e nao responde nada.
            return True
        except OSError:
            # Firmware fecha a conexao em vez de devolver fault (issue #31).
            return True
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------------ SOAP

    def _soap(self, url, action, body):
        auth = None
        for attempt in range(2):
            headers = {
                "Content-Type": f'soap+xml; charset=utf-8; action="{action}"',
                "SOAPAction": f'"{action}"',
                "User-Agent": "YooFree",
            }
            if auth:
                headers["Authorization"] = auth
            req = urllib.request.Request(
                url, data=body.encode("utf-8"), headers=headers, method="POST"
            )
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                    code = getattr(resp, "status", 200)
                    text = resp.read(MAX_BODY).decode("utf-8", "replace")
                return code, text, ""
            except urllib.error.HTTPError as e:
                try:
                    text = e.read(MAX_BODY).decode("utf-8", "replace")
                except Exception:  # noqa: BLE001
                    text = ""
                finally:
                    try:
                        e.close()
                    except Exception:  # noqa: BLE001
                        pass
                challenge = e.headers.get("WWW-Authenticate", "") if e.headers else ""
                if e.code == 401 and attempt == 0 and self.password:
                    auth = self._build_auth(challenge, url)
                    if auth:
                        continue
                return e.code, text, challenge
            except urllib.error.URLError as e:
                reason = e.reason
                if isinstance(reason, ConnectionRefusedError):
                    raise ConnectionRefusedError(str(reason)) from e
                if isinstance(reason, (TimeoutError, socket.timeout)):
                    raise TimeoutError(str(reason)) from e
                raise OSError(str(reason)) from e
        return 401, "", ""

    def _build_auth(self, challenge, url):
        if challenge.lower().startswith("basic"):
            raw = f"{self.username}:{self.password}".encode("utf-8")
            return "Basic " + base64.b64encode(raw).decode("ascii")
        if not challenge.lower().startswith("digest"):
            return None

        def param(name):
            m = re.search(rf'(?i){name}="([^"]*)"', challenge)
            return m.group(1) if m else None

        realm, nonce = param("realm"), param("nonce")
        if realm is None or nonce is None:
            return None
        qop_raw = param("qop") or ""
        qop = next((q.strip() for q in qop_raw.split(",") if q.strip() == "auth"), None)
        try:
            path = urlsplit(url).path or "/"
        except ValueError:
            path = "/"
        nc, cnonce = "00000001", "yoofree1"
        ha1 = _md5(f"{self.username}:{realm}:{self.password}")
        ha2 = _md5(f"POST:{path}")
        if qop:
            response = _md5(f"{ha1}:{nonce}:{nc}:{cnonce}:{qop}:{ha2}")
        else:
            response = _md5(f"{ha1}:{nonce}:{ha2}")
        out = (
            f'Digest username="{self.username}", realm="{realm}", '
            f'nonce="{nonce}", uri="{path}", response="{response}"'
        )
        if qop:
            out += f', qop={qop}, nc={nc}, cnonce="{cnonce}"'
        return out

    def _move_body(self, command):
        vectors = {
            "LEFT": (-0.5, 0.0, 0.0),
            "RIGHT": (0.5, 0.0, 0.0),
            "UP": (0.0, 0.5, 0.0),
            "DOWN": (0.0, -0.5, 0.0),
            "ZOOM_IN": (0.0, 0.0, 0.5),
            "ZOOM_OUT": (0.0, 0.0, -0.5),
        }
        x, y, zoom = vectors[command]
        pan_tilt = (f'<tt:PanTilt x="{x:.2f}" y="{y:.2f}"/>'
                    if x != 0.0 or y != 0.0 else "")
        z = f'<tt:Zoom x="{zoom:.2f}"/>' if zoom != 0.0 else ""
        return (
            SOAP_HEAD
            + '<tptz:ContinuousMove xmlns:tptz="http://www.onvif.org/ver20/ptz/wsdl" '
              'xmlns:tt="http://www.onvif.org/ver10/schema">'
            + f"<tptz:ProfileToken>{self.token}</tptz:ProfileToken>"
            + f"<tptz:Velocity>{pan_tilt}{z}</tptz:Velocity>"
            + "</tptz:ContinuousMove>"
            + SOAP_TAIL
        )

    def _stop_body(self):
        return (
            SOAP_HEAD
            + '<tptz:Stop xmlns:tptz="http://www.onvif.org/ver20/ptz/wsdl" '
              'xmlns:tt="http://www.onvif.org/ver10/schema">'
            + f"<tptz:ProfileToken>{self.token}</tptz:ProfileToken>"
            + "<tptz:PanTilt>true</tptz:PanTilt><tptz:Zoom>true</tptz:Zoom>"
            + "</tptz:Stop>"
            + SOAP_TAIL
        )
