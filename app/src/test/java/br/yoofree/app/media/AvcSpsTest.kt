package br.yoofree.app.media

import org.junit.Assert.assertEquals
import org.junit.Test
import java.util.Base64

class AvcSpsTest {

    @Test
    fun `sps baseline 720p tem largura e altura reais`() {
        // SPS de um stream H.264 1280x720 (baseline) gerado com x264.
        val sps = Base64.getDecoder().decode("Z0LAH9kAUAW7ARAAAAMAEAAAAwMo8YMkgA==")
        assertEquals(1280 to 720, avcDimensions(sps))
    }

    @Test
    fun `sps invalido nao derruba o muxer`() {
        assertEquals(null, avcDimensions(byteArrayOf(0x67, 0x42)))
    }
}
