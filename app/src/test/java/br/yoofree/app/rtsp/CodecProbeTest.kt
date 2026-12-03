package br.yoofree.app.rtsp

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CodecProbeTest {

    @Test
    fun `avc sps pps idr viram AVC`() {
        val probe = CodecProbe()
        assertNull(probe.observe(0x67, 40)) // SPS  -> +2
        assertNull(probe.observe(0x68, 8)) // PPS  -> +2
        assertEquals(CodecProbe.Codec.AVC, probe.observe(0x65, 900)) // IDR -> +2
        assertEquals(CodecProbe.Codec.AVC, probe.verdict)
    }

    @Test
    fun `hevc vps sps pps viram HEVC`() {
        val probe = CodecProbe()
        assertNull(probe.observe(0x40, 30)) // VPS -> +2
        assertNull(probe.observe(0x42, 40)) // SPS -> +2
        assertEquals(CodecProbe.Codec.HEVC, probe.observe(0x44, 8)) // PPS -> +2
    }

    @Test
    fun `fu-a do h264 e do hevc sao distinguiveis`() {
        assertEquals(CodecProbe.Codec.AVC, flush(0x5C, 1200)) // H.264 FU-A
        assertEquals(CodecProbe.Codec.HEVC, flush(0x62, 1200)) // HEVC FU
    }

    @Test
    fun `um pacote sozinho nao decide nada`() {
        val probe = CodecProbe()
        assertNull(probe.observe(0x67, 40))
        assertEquals(CodecProbe.Codec.UNKNOWN, probe.verdict)
    }

    @Test
    fun `veredito e emitido uma vez so`() {
        val probe = CodecProbe()
        assertEquals(CodecProbe.Codec.AVC, flush(0x67, 40))
        assertNull(probe.observe(0x40, 30))
    }

    private fun flush(firstByte: Int, length: Int): CodecProbe.Codec? {
        val probe = CodecProbe()
        var verdict: CodecProbe.Codec? = null
        repeat(3) { if (verdict == null) verdict = probe.observe(firstByte, length) }
        return verdict
    }
}
