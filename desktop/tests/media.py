"""Gera os videos sinteticos usados nos testes (nada vem de camera real)."""
import os
import tempfile

import av
import numpy as np


def sample(codec, frames=200, width=640, height=360, fps=25):
    """Caminho de um Annex-B "h264" ou "hevc" com um IDR a cada segundo."""
    path = os.path.join(tempfile.mkdtemp(prefix="yoofree-media-"), "sample." + codec)
    encoder = "libx264" if codec == "h264" else "libx265"
    with av.open(path, "w", format=codec) as out:
        stream = out.add_stream(encoder, rate=fps)
        stream.width, stream.height, stream.pix_fmt = width, height, "yuv420p"
        if codec == "h264":
            stream.options = {"g": str(fps), "bf": "0", "x264-params": "repeat-headers=1:scenecut=0"}
        else:
            stream.options = {"x265-params": f"keyint={fps}:min-keyint={fps}:bframes=0:"
                                             "scenecut=0:repeat-headers=1:log-level=error"}
        x = np.arange(width, dtype=np.uint16)
        for i in range(frames):
            img = np.zeros((height, width, 3), dtype=np.uint8)
            img[:, :, 0] = (x + i * 4) % 256
            img[:, :, 1] = (i * 3) % 256
            img[(i * 5) % (height - 40):, :, 2][:40] = 255
            for packet in stream.encode(av.VideoFrame.from_ndarray(img, format="rgb24")):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)
    return path
