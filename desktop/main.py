#!/usr/bin/env python3
"""YooFree desktop - entrada.

Uso:
  python3 main.py                 # abre a janela
  python3 main.py --host 192.168.1.2   # ja conecta na camera
  python3 main.py --host 192.168.1.2 --profile rtsp   # RTSP padrao (554)
  python3 main.py --host 192.168.1.2 --profile dvrip  # XMEye/iCSee (34567)
"""

import argparse
import os
import sys

from yoofree.ui import run


def selftest() -> int:
    """Confere, de dentro do pacote, que Qt e o FFmpeg do PyAV carregam.

    Usado pelo CI para pegar wheel quebrada ou plugin do Qt faltando antes de
    publicar o APK/.dmg. Nao abre janela nem toca na camera.
    """
    import av
    import numpy  # noqa: F401  (PyAV so importa ao converter quadro)
    from PySide6 import QtCore
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance() or QGuiApplication(["yoofree-selftest"])
    assert app is not None
    codecs = getattr(av, "library_versions", {})
    print(f"PySide6 {QtCore.__version__}")
    print(f"PyAV {av.__version__} (libavcodec {codecs.get('libavcodec', '?')})")
    decoder = av.CodecContext.create("hevc", "r")
    print(f"decoder HEVC: {decoder.codec.name}")
    print(f"audio: {audio_status()}")
    from yoofree import vault  # noqa: PLC0415  (so consulta o backend, nao le senha)

    print(f"cofre de senhas: {'disponivel' if vault.available() else 'indisponivel'}")
    return 0


def audio_status():
    """Sem placa de som e normal no CI. Sem QtMultimedia, macOS e Windows
    reprovam: no Linux ele depende da libpulse do sistema."""
    from yoofree import audio  # noqa: PLC0415

    try:
        outputs = audio.import_multimedia().QMediaDevices.audioOutputs()
        opened = audio.open_sink(8000)
    except (ImportError, OSError) as e:
        if sys.platform in ("darwin", "win32"):
            raise
        return f"indisponivel ({e})"
    if opened is None:
        return f"{len(outputs)} saida(s), nenhuma abriu"
    opened[0].stop()
    return f"{len(outputs)} saida(s), QAudioSink abriu"


def main():
    parser = argparse.ArgumentParser(description="YooFree - camera Yoosee/GW no Linux")
    parser.add_argument("--host", help="IP da camera (ex.: 192.168.1.2)")
    parser.add_argument(
        "--password",
        default=os.environ.get("YOOFREE_RTSP_PASSWORD", ""),
        help="senha RTSP (so para firmwares que pedem autenticacao)",
    )
    parser.add_argument(
        "--profile",
        choices=("yoosee", "rtsp", "dvrip"),
        default="yoosee",
        help="yoosee (padrao), rtsp (RTSP padrao com Digest) ou dvrip "
        "(XMEye/iCSee, porta 34567)",
    )
    parser.add_argument("--path", help="caminho RTSP do perfil rtsp")
    parser.add_argument("--port", type=int, default=None,
                        help="porta (padrao 554; 34567 no perfil dvrip)")
    parser.add_argument("--selftest", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.selftest:
        raise SystemExit(selftest())
    run(args.host, args.password, args.profile, args.path, args.port)


if __name__ == "__main__":
    main()
