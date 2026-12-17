"""Aviso de versao nova (consulta os lancamentos do GitHub) e atualizacao no macOS.

So atualiza quando o usuario confirma, e so o app empacotado no macOS: baixa o zip do
lancamento, confere tamanho e SHA-256 (digest informado pela API do GitHub) e troca o .app.
O hash vem do mesmo GitHub que serve o arquivo: pega corrupcao e adulteracao no caminho,
nao um lancamento comprometido.
"""

import hashlib
import json
import os
import plistlib
import platform
import re
import shlex
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from . import __version__

REPO = "Wennington123/YooFree"
API_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
TAG_PREFIX = "desktop-v"  # o repositorio tambem publica o Android (v1.0.x)
PAGE_PREFIX = f"https://github.com/{REPO}/"
ASSET_PREFIX = f"https://github.com/{REPO}/releases/download/"
INTERVAL = 24 * 3600
MAX_BYTES = 1 << 20
MAX_DOWNLOAD = 400 << 20


class UpdateError(Exception):
    """Falha ao baixar, conferir ou preparar a atualizacao (a mensagem vai ao usuario)."""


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


def _fetch_releases(timeout):
    req = urllib.request.Request(API_URL, headers={
        "User-Agent": "YooFree-desktop", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("resposta grande demais")
    return json.loads(body)


def fetch_latest(timeout=5.0):
    """Consulta a API; qualquer falha (rede, JSON, tamanho) vira None, em silencio."""
    try:
        return latest_desktop(_fetch_releases(timeout))
    except Exception:  # noqa: BLE001 - aviso de versao nunca pode quebrar o app
        return None


def find_asset(releases, version, arch):
    """(url, sha256, tamanho) do zip macOS da versao e arquitetura; None se faltar algo.

    So o nome versionado serve: o alias sem versao muda de conteudo e o digest nao o prende.
    """
    name = f"YooFree-{version}-{arch}.zip"
    tag = TAG_PREFIX + version
    for rel in releases if isinstance(releases, list) else []:
        if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease") \
                or rel.get("tag_name") != tag:
            continue
        for asset in rel.get("assets") or []:
            if not isinstance(asset, dict) or asset.get("name") != name:
                continue
            url, size, digest = (asset.get("browser_download_url"), asset.get("size"),
                                 asset.get("digest"))
            m = re.fullmatch(r"sha256:([0-9a-f]{64})", digest) if isinstance(digest, str) else None
            if (url == f"{ASSET_PREFIX}{tag}/{name}" and m
                    and isinstance(size, int) and not isinstance(size, bool)
                    and 0 < size <= MAX_DOWNLOAD):
                return url, m.group(1), size
    return None


def fetch_asset(version, arch=None, timeout=10.0):
    """Refaz a consulta no clique: o digest nunca fica guardado. None se nao der."""
    try:
        return find_asset(_fetch_releases(timeout), version, arch or platform.machine())
    except Exception:  # noqa: BLE001
        return None


def app_bundle(executable=None, frozen=None, platform_name=None):
    """.app em execucao se ele puder se atualizar sozinho; None caso contrario.

    Exige macOS, app empacotado, fora de imagem de disco e de AppTranslocation, e pasta
    gravavel (a troca e um rename na pasta que contem o .app).
    """
    if (platform_name or sys.platform) != "darwin":
        return None
    if not (getattr(sys, "frozen", False) if frozen is None else frozen):
        return None
    exe = Path(os.path.realpath(executable or sys.executable))
    bundle = next((p for p in exe.parents if p.suffix == ".app"), None)
    if bundle is None or bundle.parent == bundle:
        return None
    text = str(bundle)
    if text.startswith("/Volumes/") or "/AppTranslocation/" in text:
        return None
    if not os.access(bundle.parent, os.W_OK):
        return None
    return bundle


def download(url, dest, sha256, size, progress=None):
    """Baixa para dest conferindo tamanho exato e SHA-256; apaga o arquivo se falhar."""
    if not url.startswith(ASSET_PREFIX):
        raise UpdateError("endereço de download inesperado")
    digest, got = hashlib.sha256(), 0
    req = urllib.request.Request(url, headers={"User-Agent": "YooFree-desktop"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp, open(dest, "wb") as out:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                got += len(chunk)
                if got > size:
                    raise UpdateError("o arquivo é maior que o anunciado")
                digest.update(chunk)
                out.write(chunk)
                if progress:
                    progress(got * 100 // size)
        if got != size:
            raise UpdateError("download incompleto")
        if digest.hexdigest() != sha256:
            raise UpdateError("o SHA-256 do arquivo não confere")
    except UpdateError:
        Path(dest).unlink(missing_ok=True)
        raise
    except OSError as exc:
        Path(dest).unlink(missing_ok=True)
        raise UpdateError(f"falha no download: {exc}") from exc


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=300)


def extract_and_verify(zip_path, staging, current_bundle, version):
    """Extrai com ditto (zipfile perde symlinks) e confere assinatura, id e versao."""
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    if _run(["/usr/bin/ditto", "-x", "-k", str(zip_path), str(staging)]).returncode:
        raise UpdateError("não consegui extrair o arquivo")
    apps = [p for p in staging.iterdir() if p.suffix == ".app"]
    if len(apps) != 1:
        raise UpdateError("o arquivo não tem exatamente um app")
    new = apps[0]
    if _run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(new)]).returncode:
        raise UpdateError("a assinatura do app novo não confere")
    try:
        with open(new / "Contents" / "Info.plist", "rb") as fh:
            info = plistlib.load(fh)
        with open(current_bundle / "Contents" / "Info.plist", "rb") as fh:
            current = plistlib.load(fh)
    except (OSError, plistlib.InvalidFileException) as exc:
        raise UpdateError("Info.plist ilegível") from exc
    if info.get("CFBundleIdentifier") != current.get("CFBundleIdentifier"):
        raise UpdateError("o app novo tem outro identificador")
    if info.get("CFBundleShortVersionString") != version:
        raise UpdateError("a versão do app não é a anunciada")
    return new


def swap_script(bundle, new_app, staging, pid, log):
    """Script que espera o app sair, troca o .app (com volta atras se falhar) e reabre."""
    q = shlex.quote
    old = bundle.with_name(bundle.name + ".old")
    return f"""#!/bin/sh
exec >>{q(str(log))} 2>&1
echo "== $(date) atualizando {bundle.name}"
n=0
while kill -0 {int(pid)} 2>/dev/null; do
  n=$((n+1)); [ "$n" -gt 120 ] && echo "app nao saiu" && rm -rf {q(str(staging))} && exit 1
  sleep 0.5
done
rm -rf {q(str(old))}
mv {q(str(bundle))} {q(str(old))} || {{ echo "falha ao mover o app atual"; exit 1; }}
if ! mv {q(str(new_app))} {q(str(bundle))}; then
  echo "falha ao instalar o novo, voltando"
  mv {q(str(old))} {q(str(bundle))}
  open {q(str(bundle))}
  exit 1
fi
if ! open {q(str(bundle))}; then
  echo "o novo nao abriu, voltando"
  rm -rf {q(str(bundle))}
  mv {q(str(old))} {q(str(bundle))}
  open {q(str(bundle))}
  exit 1
fi
rm -rf {q(str(old))} {q(str(staging))}
echo "ok"
"""


def launch_swap(bundle, new_app, staging, log):
    script = Path(staging) / "swap.sh"
    script.write_text(swap_script(bundle, new_app, staging, os.getpid(), log), encoding="utf-8")
    subprocess.Popen(["/bin/sh", str(script)], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


def is_due(last_check, now, interval=INTERVAL):
    if not isinstance(last_check, (int, float)) or isinstance(last_check, bool):
        return True
    return now - last_check >= interval or last_check > now  # relogio voltou: refaz
