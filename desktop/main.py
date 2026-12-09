#!/usr/bin/env python3
"""YooFree desktop - entrada.

Uso:
  python3 main.py                 # abre a janela
  python3 main.py --host 192.168.1.2   # ja conecta na camera
"""

import argparse
import os

from yoofree.ui import run


def selftest() -> int:
    """Confere, de dentro do pacote, que Qt e o FFmpeg do PyAV carregam.

    Usado pelo CI para pegar wheel quebrada ou plugin do Qt faltando antes de
    publicar o APK/.dmg. Nao abre janela nem toca na camera.
    """
    import av
    from PySide6 import QtCore
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance() or QGuiApplication(["yoofree-selftest"])
    assert app is not None
    codecs = getattr(av, "library_versions", {})
    print(f"PySide6 {QtCore.__version__}")
    print(f"PyAV {av.__version__} (libavcodec {codecs.get('libavcodec', '?')})")
    decoder = av.CodecContext.create("hevc", "r")
    print(f"decoder HEVC: {decoder.codec.name}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="YooFree - camera Yoosee/GW no Linux")
    parser.add_argument("--host", help="IP da camera (ex.: 192.168.1.2)")
    parser.add_argument(
        "--password",
        default=os.environ.get("YOOFREE_RTSP_PASSWORD", ""),
        help="senha RTSP (so para firmwares que pedem autenticacao)",
    )
    parser.add_argument("--selftest", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.selftest:
        raise SystemExit(selftest())
    run(args.host, args.password)


if __name__ == "__main__":
    main()
