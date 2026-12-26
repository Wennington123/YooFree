"""Depacketizer H.264/AVC sobre RTP (RFC 6184, packetization-mode 0 e 1).

Usado pelo perfil RTSP padrao (cameras Xiongmai/XMEye), que podem mandar
H.264 em vez de H.265:
  - tipo 1..23: NAL unit unico
  - tipo 24   : STAP-A (varios NALs num pacote)
  - tipo 28   : FU-A (NAL fragmentado)
STAP-B, MTAP e FU-B (modo intercalado) sao ignorados.

A delimitacao do access unit (marker ou troca de timestamp) e a mesma do
HEVC, entao herda o on_rtp_payload de la.
"""

from .hevc import HevcDepacketizer


class H264Depacketizer(HevcDepacketizer):
    PARAM_TYPES = (7, 8)  # SPS, PPS

    def _accumulate(self, payload, ts):
        n = len(payload)
        t = payload[0] & 0x1F
        self._au_ts = ts

        if 1 <= t <= 23:
            self._au.extend(self._split_nals(bytes(payload)))
        elif t == 24:  # STAP-A: header[0], depois [size16][NAL]...
            i = 1
            while i + 2 <= n:
                l = (payload[i] << 8) | payload[i + 1]
                i += 2
                if l == 0 or i + l > n:
                    break
                self._au.append(bytes(payload[i:i + l]))
                i += l
        elif t == 28:  # FU-A: indicator[0], FU header[1], dados de [2]
            fu = payload[1]
            if fu & 0x80:  # start
                self._fubuf = bytearray([(payload[0] & 0xE0) | (fu & 0x1F)])
            elif not self._fubuf:
                return  # fragmento sem o inicio (pacote perdido): descarta
            self._fubuf += payload[2:]
            if fu & 0x40:  # end
                self._au.extend(self._split_nals(bytes(self._fubuf)))
                self._fubuf = bytearray()

    @staticmethod
    def _split_nals(data):
        """Separa NALs colados com start code dentro de um unico NAL RTP.

        Algumas cameras mandam SPS+PPS+IDR num FU-A so (issue #63). Um NAL
        valido nao contem 00 00 01 (emulation prevention), entao o split e seguro.
        """
        if b"\x00\x00\x01" not in data:
            return [data]
        parts = data.split(b"\x00\x00\x01")
        # os zeros antes do 00 00 01 fazem parte do start code, nao do NAL
        nals = [p.rstrip(b"\x00") for p in parts[:-1]] + [parts[-1]]
        return [p for p in nals if p]

    @staticmethod
    def nal_type(nal):
        return nal[0] & 0x1F if nal else -1

    @staticmethod
    def is_keyframe(nals):
        return any(n and (n[0] & 0x1F) == 5 for n in nals)
