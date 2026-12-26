#!/usr/bin/env python3
"""Gera site/ios/apps.json (fonte AltStore/SideStore/Feather) a partir do IPA.

Chamado pelo job `release` do workflow ios.yml. O apps.json fica no site
(https://yoofree.qd.je/ios/apps.json), servido pelo GitHub Pages.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone

REPO = "Wennington123/YooFree"
SITE = "https://yoofree.qd.je"
BUNDLE_ID = "br.yoofree.app"
APP_NAME = "YooFree"
DEVELOPER = "Wennington123"
TINT = "#7C6CF0"
ICON_URL = (
    f"https://raw.githubusercontent.com/{REPO}/main/"
    "fastlane/metadata/android/en-US/images/icon.png"
)
SUBTITLE = "Câmeras Yoosee/GW, O-KAM e RTSP na sua rede local"
DESCRIPTION = (
    "Cliente aberto e sem anúncios para câmeras Yoosee/GW (Gwell), "
    "O-KAM/VeePai (QC12) e câmeras RTSP/ONVIF. Fala direto com a câmera "
    "na rede local: sem nuvem, sem conta e sem telemetria."
)


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_versions(path: str) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        versions = data["apps"][0]["versions"]
        return [v for v in versions if isinstance(v, dict) and v.get("version")]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return []


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="versão do app (ex.: 0.1.0)")
    parser.add_argument("--ipa", required=True, help="caminho do IPA unsigned")
    parser.add_argument("--output", required=True, help="caminho do apps.json")
    parser.add_argument("--sha256", default=None, help="sha256 do IPA (calcula se omitido)")
    parser.add_argument("--min-os", default="15.0", help="versão mínima do iOS")
    parser.add_argument("--date", default=None, help="data ISO 8601 (padrão: agora UTC)")
    args = parser.parse_args()

    version = args.version
    size = os.path.getsize(args.ipa)
    digest = args.sha256 or sha256_file(args.ipa)
    date = args.date or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    download_url = (
        f"https://github.com/{REPO}/releases/download/ios-v{version}/YooFree-{version}.ipa"
    )

    entry = {
        "version": version,
        "date": date,
        "localizedDescription": (
            f"YooFree iOS {version} (IPA unsigned; assine com SideStore, "
            "Feather ou Impactor, ou rode dentro do LiveContainer)."
        ),
        "downloadURL": download_url,
        "size": size,
        "minOSVersion": args.min_os,
        "sha256": digest,
    }

    previous = [v for v in load_versions(args.output) if v.get("version") != version]
    versions = ([entry] + previous)[:10]

    source = {
        "name": APP_NAME,
        "identifier": f"{BUNDLE_ID}.source",
        "subtitle": SUBTITLE,
        "description": DESCRIPTION,
        "iconURL": ICON_URL,
        "website": SITE,
        "tintColor": TINT,
        "featuredApps": [BUNDLE_ID],
        "apps": [
            {
                "name": APP_NAME,
                "bundleIdentifier": BUNDLE_ID,
                "developerName": DEVELOPER,
                "subtitle": SUBTITLE,
                "localizedDescription": DESCRIPTION,
                "iconURL": ICON_URL,
                "tintColor": TINT,
                "category": "utilities",
                "versions": versions,
            }
        ],
        "news": [],
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        json.dump(source, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"apps.json -> {args.output} (versão {version}, {size} bytes, sha256 {digest[:12]}…)")


if __name__ == "__main__":
    main()
