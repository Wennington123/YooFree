"""Depacketizer H.264: NALs colados com start code dentro de um unico NAL RTP.

Algumas cameras Yoosee mandam SPS, PPS e IDR num FU-A so (issue #63). Sem
separar nos start codes, o AU fica com um NAL de tipo 7 e o DecodeWorker nunca
acha keyframe (tela preta com "Ao vivo - video H.264").
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from yoofree.h264 import H264Depacketizer  # noqa: E402

# Pedaco de um FU-A real da camera do issue #63: indicador 3C (FU-A, NRI 1),
# FU header 87 (start + tipo 7), dados = SPS sem header + start codes + PPS + IDR.
SPS_PAYLOAD = bytes.fromhex("640032ad" + "e050")
PPS = bytes.fromhex("28ee3cb0")
IDR = bytes.fromhex("25b82001")
START = b"\x00\x00\x00\x01"


class SplitNalsTest(unittest.TestCase):
    def test_fu_a_colado_vira_sps_pps_idr(self):
        data = SPS_PAYLOAD + START + PPS + START + IDR
        payload = bytes([0x3C, 0xC7]) + data
        au = H264Depacketizer().on_rtp_payload(payload, True, 90000)
        self.assertIsNotNone(au)
        self.assertEqual(len(au.nals), 3)
        self.assertEqual([H264Depacketizer.nal_type(n) for n in au.nals], [7, 8, 5])
        self.assertEqual(au.nals[0], bytes([0x27]) + SPS_PAYLOAD)
        self.assertEqual(au.nals[1], PPS)
        self.assertEqual(au.nals[2], IDR)
        self.assertTrue(H264Depacketizer.is_keyframe(au.nals))

    def test_nal_unico_colado_tambem_separa(self):
        payload = bytes([0x27]) + SPS_PAYLOAD + START + PPS + START + IDR
        au = H264Depacketizer().on_rtp_payload(payload, True, 90000)
        self.assertEqual([H264Depacketizer.nal_type(n) for n in au.nals], [7, 8, 5])
        self.assertTrue(H264Depacketizer.is_keyframe(au.nals))

    def test_nal_normal_com_emulation_prevention_fica_intacto(self):
        nal = bytes([0x65]) + bytes.fromhex("00000301aa")
        au = H264Depacketizer().on_rtp_payload(nal, True, 90000)
        self.assertEqual(au.nals, [nal])

    def test_emulation_prevention_nao_quebra_no_meio_do_fu_a(self):
        # 00 00 03 01 e RBSP valido, nao start code: o NAL continua unico.
        corpo = bytes.fromhex("00000301" + "aabb")
        payload = bytes([0x7C, 0xC5]) + corpo  # FU-A start+end, tipo 5
        au = H264Depacketizer().on_rtp_payload(payload, True, 90000)
        self.assertEqual(au.nals, [bytes([0x65]) + corpo])


if __name__ == "__main__":
    unittest.main()
