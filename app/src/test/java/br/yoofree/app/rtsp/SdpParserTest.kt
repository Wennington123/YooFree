package br.yoofree.app.rtsp

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test
import java.util.Base64

class SdpParserTest {
    @Test fun parsesAvcWithRtpmapAndSprop() {
        val sps = byteArrayOf(0x67, 0x42, 0x00, 0x1f.toByte())
        val pps = byteArrayOf(0x68, 0xce.toByte(), 0x3c, 0x80.toByte())
        val sdp = """
            m=video 0 RTP/AVP 96
            a=rtpmap:96 H264/90000
            a=fmtp:96 packetization-mode=1; sprop-parameter-sets=${b64(sps)},${b64(pps)}
            a=control:trackID=0
            m=audio 0 RTP/AVP 8
            a=rtpmap:8 PCMA/8000
            a=control:trackID=1
        """.trimIndent()
        val info = SdpParser.parse(sdp, "rtsp://192.168.1.50:10554/tcp/av0_0", "192.168.1.50", 10554)
        assertEquals("rtsp://192.168.1.50:10554/tcp/av0_0/trackID=0", info.videoUrl)
        assertEquals("rtsp://192.168.1.50:10554/tcp/av0_0/trackID=1", info.audioUrl)
        assertEquals("AVC", info.videoCodec)
        assertEquals(setOf(96), info.videoPts)
        assertEquals(setOf(8), info.audioPts)
        assertNotNull(info.sps)
        assertNotNull(info.pps)
    }

    @Test fun parsesPcma16000AudioRate() {
        val sdp = "m=audio 0 RTP/AVP 8\na=rtpmap:8 PCMA/16000\na=control:trackID=1"
        val info = SdpParser.parse(sdp, "rtsp://192.168.1.50/onvif1", "192.168.1.50", 554)
        assertEquals(16000, info.audioRate)
    }

    @Test fun infersCodecFromSpropWithoutRtpmap() {
        val sps = byteArrayOf(0x42, 0x01, 0x01, 0x01)
        val sdp = "m=video 0 RTP/AVP 97\na=fmtp:97 sprop-sps=${b64(sps)};sprop-pps=AA==\na=control:streamid=0"
        val info = SdpParser.parse(sdp, "rtsp://10.0.0.2/13", "10.0.0.2", 554)
        assertEquals("HEVC", info.videoCodec)
        assertEquals(setOf(97), info.videoPts)
    }

    @Test fun hevcRtpmapAndVps() {
        val sdp = "m=video 0 RTP/AVP 98\na=rtpmap:98 H265/90000\na=fmtp:98 sprop-vps=AA==;sprop-sps=AA==;sprop-pps=AA==\na=control:trackID=0"
        val info = SdpParser.parse(sdp, "rtsp://h/live", "h", 554)
        assertEquals("HEVC", info.videoCodec)
        assertNotNull(info.vps)
    }

    private fun b64(b: ByteArray) = Base64.getEncoder().encodeToString(b)
}
