"""Cameras salvas: cameras.json no diretorio de config do usuario.

O arquivo NUNCA tem senha: ela fica no cofre (vault.py). Um password=<valor>
digitado no caminho vira o marcador {senha} antes de salvar (rtsp.py troca de
volta so em memoria). Escrita atomica: tmp no mesmo diretorio + fsync +
os.replace, para uma queda no meio nao corromper a lista.

YOOFREE_CONFIG_DIR sobrescreve o diretorio (usado nos testes).
"""

import json
import os
import uuid
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .dvrip import PROFILE_DVRIP
from .rtsp import DEFAULT_PATHS, PASSWORD_MARKER, PROFILE_RTSP, PROFILE_YOOSEE

FILE_NAME = "cameras.json"
VERSION = 1
SPLITS = ("", "top", "bottom", "off")


@dataclass
class Camera:
    name: str = ""
    host: str = ""
    port: int = 554
    profile: str = PROFILE_YOOSEE
    path: str = ""
    user: str = "admin"
    substream: bool = True  # stream=1 na grade quando o caminho e o padrao XM
    # senha recusada pela camera: nao reconecta sozinho (nem ao reabrir o app)
    # ate a senha ser trocada. Booleano, sem hash da senha.
    auth_failed: bool = False
    dvrip_failed: bool = False  # DVRIP recusou: nao reenviar por ele
    # tipo dvrip: o usuario marcou "Câmera sem senha" (admin vazio de fabrica).
    # So com isso a senha vazia e enviada; nunca e tentada sozinha.
    no_password: bool = False
    # tipo dvrip: canal (lente) deste quadro numa camera multi-lente
    channel: int = 0
    # no canal 0: quantos canais ja viraram quadro (excluir uma lente nao a recria)
    lenses: int = 0
    # tipo dvrip: duas imagens empilhadas num video so. "top"/"bottom": este
    # quadro mostra a metade de cima/baixo; "off": nao dividir; "": nao decidido
    split: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    @property
    def label(self):
        return self.name or self.host

    def account(self):
        """Conta DVRIP (host, porta, usuario): lentes da mesma camera a dividem."""
        if self.profile != PROFILE_DVRIP:
            return None
        return (self.host, self.port, self.user)

    def effective_path(self):
        if self.profile != PROFILE_RTSP:
            return None
        return self.path or DEFAULT_PATHS[PROFILE_RTSP]

    @classmethod
    def from_dict(cls, d):
        known = {f.name for f in fields(cls)}
        cam = cls(**{k: v for k, v in d.items() if k in known})
        cam.port = int(cam.port or 554)
        if cam.profile not in (PROFILE_YOOSEE, PROFILE_RTSP, PROFILE_DVRIP):
            cam.profile = PROFILE_YOOSEE
        cam.no_password = cam.no_password is True and cam.profile == PROFILE_DVRIP
        cam.channel = _small_int(cam.channel) if cam.profile == PROFILE_DVRIP else 0
        cam.lenses = _small_int(cam.lenses)
        if cam.profile != PROFILE_DVRIP or cam.split not in SPLITS:
            cam.split = ""
        return cam


def _small_int(value):
    try:
        return min(max(int(value), 0), 255)
    except (TypeError, ValueError):
        return 0


def config_dir():
    env = os.environ.get("YOOFREE_CONFIG_DIR")
    if env:
        return Path(env)
    from PySide6.QtCore import QStandardPaths  # noqa: PLC0415

    loc = QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)
    return Path(loc) if loc else Path.home() / ".config" / "YooFree"


def _check_no_secret(cam):
    """Defesa extra: password=<valor> preenchido nunca vai para o arquivo."""
    for part in (cam.path or "").split("&"):
        key, eq, val = part.partition("=")
        if eq and key.lower() == "password" and val and val != PASSWORD_MARKER:
            raise ValueError("caminho com senha preenchida: use o marcador {senha}")


VIEW_FILE = "view.json"  # preferencias de tela (layout, lista lateral)


def load_view(directory):
    try:
        data = json.loads((Path(directory) / VIEW_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_view(directory, view):
    Path(directory).mkdir(parents=True, exist_ok=True)
    (Path(directory) / VIEW_FILE).write_text(json.dumps(view), encoding="utf-8")


class CameraStore:
    def __init__(self, directory=None):
        self.dir = Path(directory) if directory else config_dir()
        self.path = self.dir / FILE_NAME
        self.cameras = []
        self.load_error = None

    def load(self):
        self.cameras = []
        self.load_error = None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.cameras = [Camera.from_dict(c) for c in data.get("cameras", [])]
        except FileNotFoundError:
            pass
        except (ValueError, TypeError, AttributeError) as e:
            # nao sobrescreve um arquivo ilegivel: guarda copia antes do proximo save
            self.load_error = f"cameras.json ilegivel ({type(e).__name__})"
        return self.cameras

    def save(self):
        for cam in self.cameras:
            _check_no_secret(cam)
        self.dir.mkdir(parents=True, exist_ok=True)
        if self.load_error and self.path.exists():
            os.replace(self.path, self.path.with_suffix(".json.corrompido"))
            self.load_error = None
        payload = {"version": VERSION, "cameras": [asdict(c) for c in self.cameras]}
        tmp = self.path.with_suffix(".json.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)

    def get(self, cam_id):
        return next((c for c in self.cameras if c.id == cam_id), None)

    def upsert(self, cam):
        for i, c in enumerate(self.cameras):
            if c.id == cam.id:
                self.cameras[i] = cam
                break
        else:
            self.cameras.append(cam)
        self.save()

    def insert_after(self, after_id, cams):
        """Insere logo depois de after_id (ou no fim) e salva."""
        index = next((i + 1 for i, c in enumerate(self.cameras) if c.id == after_id),
                     len(self.cameras))
        self.cameras[index:index] = cams
        self.save()

    def reorder(self, ids):
        """Grava a nova ordem; quem nao esta em ids fica no fim, como estava."""
        position = {cam_id: i for i, cam_id in enumerate(ids)}
        self.cameras.sort(key=lambda c: position.get(c.id, len(position)))
        self.save()

    def remove(self, cam_id):
        self.cameras = [c for c in self.cameras if c.id != cam_id]
        self.save()
