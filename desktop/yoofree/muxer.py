"""Muxer MP4 proprio para HEVC e H.264 (uma faixa de video, moov no fim).

Port do Mp4Muxer.kt do Android: escreve os boxes na mao, entao nao depende de
nenhuma lib de muxing. A gravacao comeca no primeiro keyframe (IDR) para nao
deixar artefatos nos primeiros segundos, e apos uma reconexao espera o
proximo keyframe (`wait_for_next_keyframe`).
"""

import struct

START = b"\x00\x00\x00\x01"
TS = 90_000  # timescale do video (mesmo clock do RTP)


def _box(t, payload):
    return struct.pack(">I", 8 + len(payload)) + t + payload


def _full(t, version, flags, payload):
    return _box(t, bytes([version]) + struct.pack(">I", flags)[1:] + payload)


def _u32(v):
    return struct.pack(">I", v & 0xFFFFFFFF)


def _u16(v):
    return struct.pack(">H", v & 0xFFFF)


def _matrix():
    return b"".join(_u32(v) for v in (0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000))


class _Bits:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def u(self, n):
        v = 0
        for _ in range(n):
            byte = self.data[self.pos >> 3]
            bit = (byte >> (7 - (self.pos & 7))) & 1
            v = (v << 1) | bit
            self.pos += 1
        return v

    def ue(self):
        zeros = 0
        while self.u(1) == 0:
            zeros += 1
            if zeros > 32:
                raise ValueError("exp-golomb invalido")
        return (1 << zeros) - 1 + (self.u(zeros) if zeros else 0)

    def se(self):
        v = self.ue()
        return (v + 1) // 2 if v & 1 else -(v // 2)


def _avc_dimensions(sps):
    """Largura/altura do SPS H.264 (remove emulation prevention e le o RBSP)."""
    try:
        rbsp = bytearray()
        zeros = 0
        for b in sps[1:]:
            if zeros >= 2 and b == 3:
                zeros = 0
                continue
            rbsp.append(b)
            zeros = zeros + 1 if b == 0 else 0
        bits = _Bits(bytes(rbsp))
        profile = bits.u(8)
        bits.u(8)
        bits.u(8)
        bits.u(8)
        bits.ue()  # seq_parameter_set_id
        chroma = 1
        if profile in (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135):
            chroma = bits.ue()
            if chroma == 3:
                bits.u(1)
            bits.ue()  # bit_depth_luma_minus8
            bits.ue()  # bit_depth_chroma_minus8
            bits.u(1)  # qpprime_y_zero_transform_bypass_flag
            if bits.u(1):  # seq_scaling_matrix_present_flag
                for i in range(8 if chroma != 3 else 12):
                    if bits.u(1):
                        size = 16 if i < 6 else 64
                        last = 8
                        nxt = 8
                        for _ in range(size):
                            if nxt != 0:
                                nxt = (last + bits.se() + 256) % 256
                            last = nxt if nxt != 0 else last
        bits.ue()  # log2_max_frame_num_minus4
        poc = bits.ue()
        if poc == 0:
            bits.ue()
        elif poc == 1:
            bits.u(1)
            bits.se()
            bits.se()
            for _ in range(bits.ue()):
                bits.se()
        bits.ue()  # max_num_ref_frames
        bits.u(1)  # gaps_in_frame_num_value_allowed_flag
        w_mbs = bits.ue() + 1
        h_map = bits.ue() + 1
        frame_mbs = bits.u(1)
        if not frame_mbs:
            bits.u(1)  # mb_adaptive_frame_field_flag
        bits.u(1)  # direct_8x8_inference_flag
        crop = bits.u(1)
        cl = cr = ct = cb = 0
        if crop:
            cl, cr, ct, cb = bits.ue(), bits.ue(), bits.ue(), bits.ue()
        sub_w = 2 if chroma in (1, 2) else 1
        sub_h = 2 if chroma == 1 else 1
        crop_unit_x = sub_w
        crop_unit_y = sub_h * (2 - frame_mbs)
        width = w_mbs * 16 - (cl + cr) * crop_unit_x
        height = h_map * 16 * (2 - frame_mbs) - (ct + cb) * crop_unit_y
        if width <= 0 or height <= 0:
            return None
        return width, height
    except (IndexError, ValueError, struct.error):
        return None


class Mp4Muxer:
    """Grava MP4 sem re-encode: os NALs da camera vao direto pro container."""

    def __init__(self, path, vps, sps, pps, width=1920, height=1080, avc=False,
                 start_at_keyframe=True):
        self.path = str(path)
        self.vps, self.sps, self.pps = vps, sps, pps
        self.avc = bool(avc)
        self.width, self.height = width, height
        if self.avc:
            dims = _avc_dimensions(sps)
            if dims:
                self.width, self.height = dims

        self._sizes = []
        self._times = []
        self._syncs = []
        self._first_ts = None
        self._last_ts = -1
        self._closed = False
        self._awaiting_keyframe = bool(start_at_keyframe)

        self._fh = open(self.path, "w+b")
        brand = b"avc1" if self.avc else b"hvc1"
        self._fh.write(_box(
            b"ftyp", b"isom" + _u32(0x200) + b"isomiso2" + brand + b"mp41"
        ))
        self._fh.write(_u32(0) + b"mdat")  # tamanho corrigido no fim
        self._mdat_start = self._fh.tell()

    @property
    def sample_count(self):
        return len(self._sizes)

    def wait_for_next_keyframe(self):
        """Chamado quando a sessao reconecta: espera o proximo IDR."""
        self._awaiting_keyframe = True

    def add_access_unit(self, nals, pts_us):
        if self._closed:
            return
        key = self._is_keyframe(nals)
        if self._awaiting_keyframe:
            if not key:
                return
            self._awaiting_keyframe = False
        chunk = self._sample(nals)
        if not chunk:
            return
        self._sizes.append(len(chunk))
        if self._first_ts is None:
            self._first_ts = pts_us
        ts = (pts_us - self._first_ts) * TS // 1_000_000
        if ts <= self._last_ts:
            ts = self._last_ts + 1
        self._last_ts = ts
        self._times.append(ts)
        if key:
            self._syncs.append(len(self._sizes))
        self._fh.write(chunk)

    def close(self):
        if self._closed:
            return
        self._closed = True
        if not self._sizes:
            self._fh.close()
            return
        mdat_end = self._fh.tell()
        self._fh.seek(self._mdat_start - 8)
        self._fh.write(_u32(mdat_end - self._mdat_start + 8))
        self._fh.seek(mdat_end)
        self._fh.write(self._moov())
        self._fh.close()

    # ------------------------------------------------------------- amostras

    def _sample(self, nals):
        out = bytearray()
        for n in nals:
            if len(n) < 2:
                continue
            if self.avc:
                # SPS (7), PPS (8) e AUD (9) vao no avcC / nao entram na amostra
                if (n[0] & 0x1F) in (7, 8, 9):
                    continue
            else:
                t = (n[0] >> 1) & 0x3F
                if t in (32, 33, 34):  # parametros vao no hvcC
                    continue
            out += _u32(len(n)) + n
        return bytes(out)

    def _is_keyframe(self, nals):
        for n in nals:
            if len(n) < 2:
                continue
            if self.avc:
                if (n[0] & 0x1F) == 5:
                    return True
            elif 16 <= ((n[0] >> 1) & 0x3F) <= 21:
                return True
        return False

    # ---------------------------------------------------------------- boxes

    def _hvcC(self):
        hvcc = bytearray([1])
        hvcc += self.sps[3:15]
        hvcc += _u16(0xF000)
        hvcc += bytes([0xFC, 0xFC | 1, 0xF8, 0xF8])
        hvcc += _u16(0)
        sub = self.sps[2] if len(self.sps) > 2 else 0
        layers = ((sub >> 3) & 0x07) + 1
        nested = sub & 1
        hvcc += bytes([((0 & 3) << 6) | ((layers & 7) << 3) | ((nested & 1) << 2) | 3])
        hvcc += bytes([3])
        for t, nal in ((32, self.vps), (33, self.sps), (34, self.pps)):
            hvcc += bytes([0x80 | t]) + _u16(1) + _u16(len(nal)) + nal
        return _box(b"hvcC", bytes(hvcc))

    def _avcC(self):
        sps, pps = self.sps, self.pps
        avcc = bytearray([1])
        avcc.append(sps[1] if len(sps) > 1 else 0x42)
        avcc.append(sps[2] if len(sps) > 2 else 0xE0)
        avcc.append(sps[3] if len(sps) > 3 else 0x1F)
        avcc.append(0xFF)  # lengthSizeMinusOne = 3 (4 bytes por NAL)
        avcc.append(0xE1)  # numOfSequenceParameterSets = 1
        avcc += _u16(len(sps)) + sps
        avcc.append(1)
        avcc += _u16(len(pps)) + pps
        return _box(b"avcC", bytes(avcc))

    def _moov(self):
        duration = self._times[-1] if self._times else 0

        if self.avc:
            config = self._avcC()
            entry = b"avc1"
        else:
            config = self._hvcC()
            entry = b"hvc1"

        visual = (
            b"\x00" * 6 + _u16(1) + b"\x00" * 16
            + _u16(self.width) + _u16(self.height)
            + _u32(0x00480000) + _u32(0x00480000) + _u32(0)
            + _u16(1) + b"\x00" * 32 + _u16(0x0018) + _u16(0xFFFF)
            + config
        )
        stsd = _full(b"stsd", 0, 0, _u32(1) + _box(entry, visual))

        entries = []
        for i, t in enumerate(self._times):
            d = (self._times[i + 1] - t) if i + 1 < len(self._times) else (t - self._times[i - 1] if i else 3000)
            d = d if d > 0 else 3000
            if entries and entries[-1][1] == d:
                entries[-1][0] += 1
            else:
                entries.append([1, d])
        stts = _full(b"stts", 0, 0, _u32(len(entries)) + b"".join(_u32(c) + _u32(d) for c, d in entries))
        stsc = _full(b"stsc", 0, 0, _u32(1) + _u32(1) + _u32(len(self._sizes)) + _u32(1))
        stsz = _full(b"stsz", 0, 0, _u32(0) + _u32(len(self._sizes)) + b"".join(_u32(s) for s in self._sizes))
        stco = _full(b"stco", 0, 0, _u32(1) + _u32(self._mdat_start))
        stss = _full(b"stss", 0, 0, _u32(len(self._syncs)) + b"".join(_u32(s) for s in self._syncs))

        stbl = _box(b"stbl", stsd + stts + stsc + stsz + stco + stss)
        dinf = _box(b"dinf", _full(b"dref", 0, 0, _u32(1) + _full(b"url ", 0, 1, b"")))
        vmhd = _full(b"vmhd", 0, 1, _u16(0) * 4)
        minf = _box(b"minf", vmhd + dinf + stbl)

        mdhd = _full(b"mdhd", 0, 0, _u32(0) + _u32(0) + _u32(TS) + _u32(duration) + _u16(0x55C4) + _u16(0))
        hdlr = _full(b"hdlr", 0, 0, _u32(0) + b"vide" + b"\x00" * 12 + b"VideoHandler\x00")
        mdia = _box(b"mdia", mdhd + hdlr + minf)

        dur_ms = duration * 1000 // TS
        m = _matrix()
        tkhd = _full(
            b"tkhd", 0, 7,
            _u32(0) + _u32(0) + _u32(1) + _u32(0) + _u32(dur_ms) + b"\x00" * 8
            + _u16(0) * 4 + m + _u32(self.width << 16) + _u32(self.height << 16),
        )
        trak = _box(b"trak", tkhd + mdia)

        mvhd = _full(
            b"mvhd", 0, 0,
            _u32(0) + _u32(0) + _u32(1000) + _u32(dur_ms) + _u32(0x10000) + _u16(0x100)
            + b"\x00" * 10 + m + b"\x00" * 24 + _u32(2),
        )
        return _box(b"moov", mvhd + trak)
