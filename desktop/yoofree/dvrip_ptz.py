"""PTZ pela sessao DVRIP (OPPTZControl, mensagem 1400).

Movimento continuo: start(acao, velocidade) ate stop(). Convencao do
python-dvr (ptz_step): Preset 65535 inicia, o mesmo comando com Preset -1
para. Se o stop se perder a camera segue girando, entao: trocar de acao para
a anterior antes, e o logout da sessao manda stop do movimento ativo.

"Nao suporta": Ret 118 (protocolo PTZ nao configurado), 502 (comando
invalido) ou 605 (recurso nao suportado) -> DvripError(UNSUPPORTED) e
self.supported = False; dai em diante levanta sem tocar a rede.
supported = None ate o primeiro comando respondido.

Metodos bloqueiam (rede): chamar fora da thread da UI.

Nomes dos comandos portados de OpenIPC/python-dvr (dvrip.py, DVRIPCam.ptz),
licenca MIT, Copyright (c) 2017 Eliot Kent Woodrich (texto completo da
licenca no topo de dvrip.py).
"""

from __future__ import annotations

import threading

from .dvrip import (
    FATAL,
    MSG_PTZ,
    PERMISSION_DENIED,
    RET_OK,
    UNSUPPORTED,
    DvripError,
    reply_ret,
    ret_text,
)

UP = "up"
DOWN = "down"
LEFT = "left"
RIGHT = "right"
UP_LEFT = "up_left"
UP_RIGHT = "up_right"
DOWN_LEFT = "down_left"
DOWN_RIGHT = "down_right"
ZOOM_IN = "zoom_in"
ZOOM_OUT = "zoom_out"
FOCUS_NEAR = "focus_near"
FOCUS_FAR = "focus_far"
IRIS_OPEN = "iris_open"
IRIS_CLOSE = "iris_close"

DIRECTIONS = (UP, DOWN, LEFT, RIGHT, UP_LEFT, UP_RIGHT, DOWN_LEFT, DOWN_RIGHT)

_COMMANDS = {
    UP: "DirectionUp",
    DOWN: "DirectionDown",
    LEFT: "DirectionLeft",
    RIGHT: "DirectionRight",
    UP_LEFT: "DirectionLeftUp",
    UP_RIGHT: "DirectionRightUp",
    DOWN_LEFT: "DirectionLeftDown",
    DOWN_RIGHT: "DirectionRightDown",
    ZOOM_IN: "ZoomTile",  # grafia do firmware/python-dvr
    ZOOM_OUT: "ZoomWide",
    FOCUS_NEAR: "FocusNear",
    FOCUS_FAR: "FocusFar",
    IRIS_OPEN: "IrisLarge",
    IRIS_CLOSE: "IrisSmall",
}

UNSUPPORTED_RETS = (118, 502, 605)
SPEED_MIN, SPEED_MAX, SPEED_DEFAULT = 1, 8, 5
PRESET_MIN, PRESET_MAX = 1, 255
_PRESET_START = 65535
_PRESET_STOP = -1


class DvripPtz:
    def __init__(self, session, channel=0):
        self.session = session
        self.channel = int(channel)
        self.supported = None
        self._active = None
        # RLock: on_state(OFFLINE) -> logout() -> stop() pode reentrar na mesma thread
        self._lock = threading.RLock()
        session.add_close_hook(self._stop_quietly)

    def start(self, action, speed=SPEED_DEFAULT):
        """Comeca a mover/zoom/foco/iris ate stop()."""
        cmd = _COMMANDS.get(action)
        if cmd is None:
            raise ValueError("acao PTZ desconhecida")
        step = _clamp_speed(speed)
        with self._lock:
            if self._active is not None and self._active[0] != cmd:
                self._send_stop()
            self._send(cmd, _PRESET_START, step, "SetBegin")
            self._active = (cmd, step)

    def stop(self):
        with self._lock:
            if self._active is not None:
                self._send_stop()

    def set_preset(self, number):
        self._preset("SetPreset", number)

    def goto_preset(self, number):
        self._preset("GotoPreset", number)

    def clear_preset(self, number):
        self._preset("ClearPreset", number)

    # ------------------------------------------------------------ interno

    def _preset(self, cmd, number):
        if isinstance(number, bool) or not isinstance(number, int):
            raise ValueError("preset deve ser inteiro")
        if not PRESET_MIN <= number <= PRESET_MAX:
            raise ValueError(f"preset fora de {PRESET_MIN}..{PRESET_MAX}")
        with self._lock:
            self._send(cmd, number, SPEED_DEFAULT, "Start")

    def _send_stop(self):
        cmd, step = self._active
        self._active = None
        self._send(cmd, _PRESET_STOP, step, "SetBegin")

    def _stop_quietly(self):
        try:
            self.stop()
        except DvripError:
            pass

    def _send(self, cmd, preset, step, pattern):
        if self.supported is False:
            raise DvripError(UNSUPPORTED, "A câmera não suporta PTZ")
        body = {
            "Name": "OPPTZControl",
            "OPPTZControl": {
                "Command": cmd,
                "Parameter": {
                    "AUX": {"Number": 0, "Status": "On"},
                    "Channel": self.channel,
                    "MenuOpts": "Enter",
                    "POINT": {"bottom": 0, "left": 0, "right": 0, "top": 0},
                    "Pattern": pattern,
                    "Preset": preset,
                    "Step": step,
                    "Tour": 0,
                },
            },
        }
        ret = reply_ret(self.session.request(MSG_PTZ, body))
        if ret in RET_OK:
            self.supported = True
            return
        if ret in UNSUPPORTED_RETS:
            self.supported = False
            raise DvripError(UNSUPPORTED, "A câmera não suporta PTZ", ret=ret)
        if ret == 107:
            raise DvripError(PERMISSION_DENIED, ret=ret)
        raise DvripError(FATAL, f"PTZ recusado ({ret_text(ret)})", ret=ret)


def _clamp_speed(speed):
    try:
        s = int(speed)
    except (TypeError, ValueError):
        s = SPEED_DEFAULT
    return min(SPEED_MAX, max(SPEED_MIN, s))
