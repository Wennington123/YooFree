"""Senhas das cameras no cofre do sistema (Keychain, Credential Manager,
Secret Service/KWallet) via `keyring`.

Import opcional: sem keyring, ou com um backend que nao e cofre de verdade
(arquivo em texto puro do keyrings.alt, "fail", "null"...), nada e salvo e o
app pede a senha a cada sessao. Senha NUNCA vai para arquivo do app.

A chave no cofre e o id (uuid) da camera, nao o IP: editar o IP nao deixa
senha orfa.
"""

SERVICE = "YooFree"

# backends aceitos (prefixo do modulo); qualquer outro e recusado
_SECURE = (
    "keyring.backends.macOS",
    "keyring.backends.Windows",
    "keyring.backends.SecretService",
    "keyring.backends.libsecret",
    "keyring.backends.kwallet",
)

# ponto de injecao para teste: backend extra aceito (ex.: cofre em memoria)
_extra_trusted = ()


def trust_backend_for_tests(*classes):
    global _extra_trusted
    _extra_trusted = tuple(classes)


def _keyring():
    try:
        import keyring  # noqa: PLC0415  (import tardio e opcional)
    except Exception:  # noqa: BLE001
        return None
    return keyring


def _secure(backend):
    if isinstance(backend, _extra_trusted):
        return True
    mod = type(backend).__module__
    if mod.startswith("keyring.backends.chainer"):
        # o chainer grava no primeiro que aceitar: todos precisam ser seguros
        inner = [b for b in getattr(backend, "backends", []) if _priority(b) > 0]
        return bool(inner) and all(_secure(b) for b in inner)
    return mod.startswith(_SECURE)


def _priority(backend):
    try:
        return float(backend.priority)
    except Exception:  # noqa: BLE001
        return 0


def _backend():
    kr = _keyring()
    if kr is None:
        return None
    try:
        backend = kr.get_keyring()
    except Exception:  # noqa: BLE001
        return None
    return backend if _secure(backend) else None


def available():
    """True se ha um cofre seguro para guardar senha."""
    return _backend() is not None


def get(cam_id):
    backend = _backend()
    if backend is None or not cam_id:
        return None
    try:
        return backend.get_password(SERVICE, cam_id)
    except Exception:  # noqa: BLE001
        return None


def set(cam_id, password):  # noqa: A001
    """Grava; devolve False se nao ha cofre ou ele recusou."""
    backend = _backend()
    if backend is None or not cam_id or not password:
        return False
    try:
        backend.set_password(SERVICE, cam_id, password)
        return True
    except Exception:  # noqa: BLE001
        return False


def delete(cam_id):
    backend = _backend()
    if backend is None or not cam_id:
        return False
    try:
        backend.delete_password(SERVICE, cam_id)
        return True
    except Exception:  # noqa: BLE001  (ja nao existia, cofre travado...)
        return False
