"""Aviso de versao nova: consulta os lancamentos do GitHub e compara. Nunca instala nada."""

import json
import re
import urllib.request

from . import __version__

REPO = "Wennington123/YooFree"
API_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
TAG_PREFIX = "desktop-v"  # o repositorio tambem publica o Android (v1.0.x)
PAGE_PREFIX = f"https://github.com/{REPO}/"
INTERVAL = 24 * 3600
MAX_BYTES = 1 << 20


def parse_version(text):
    """'0.3.1' -> (0, 3, 1); None se nao for numerico simples."""
    if not isinstance(text, str) or not re.fullmatch(r"\d+(\.\d+){0,3}", text.strip()):
        return None
    return tuple(int(p) for p in text.strip().split("."))


def is_newer(candidate, current=__version__):
    a, b = parse_version(candidate), parse_version(current)
    return a is not None and b is not None and a > b


def safe_url(url):
    return isinstance(url, str) and url.startswith(PAGE_PREFIX)


def latest_desktop(releases):
    """(versao, url) do maior lancamento desktop publicado; None se nao houver."""
    best = None
    for rel in releases if isinstance(releases, list) else []:
        if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
            continue
        tag = rel.get("tag_name")
        if not isinstance(tag, str) or not tag.startswith(TAG_PREFIX):
            continue
        version = tag[len(TAG_PREFIX):]
        parsed = parse_version(version)
        url = rel.get("html_url")
        if parsed is None or not safe_url(url):
            continue
        if best is None or parsed > best[0]:
            best = (parsed, version, url)
    return best[1:] if best else None


def fetch_latest(timeout=5.0):
    """Consulta a API; qualquer falha (rede, JSON, tamanho) vira None, em silencio."""
    try:
        req = urllib.request.Request(API_URL, headers={
            "User-Agent": "YooFree-desktop", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            return None
        return latest_desktop(json.loads(body))
    except Exception:  # noqa: BLE001 - aviso de versao nunca pode quebrar o app
        return None


def is_due(last_check, now, interval=INTERVAL):
    if not isinstance(last_check, (int, float)) or isinstance(last_check, bool):
        return True
    return now - last_check >= interval or last_check > now  # relogio voltou: refaz
