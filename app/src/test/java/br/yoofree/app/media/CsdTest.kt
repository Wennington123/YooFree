package br.yoofree.app.media

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Base64

class CsdTest {
    private val sps = Base64.getDecoder().decode("Z0LAH9kAUAW7ARAAAAMAEAAAAwMo8YMkgA==")

    @Test fun `sps igual com padding no fim e equivalente`() {
        val withPadding = sps + byteArrayOf(0, 0, 0)
        assertTrue(Csd.avcSpsEquivalent(sps, withPadding))
    }

    @Test fun `sps com dimensoes ou perfil diferentes nao e equivalente`() {
        val changed = sps.copyOf()
        changed[3] = (changed[3] + 1).toByte() // level_idc
        assertFalse(Csd.avcSpsEquivalent(sps, changed))
    }

    @Test fun `pps normaliza zeros finais`() {
        val pps = byteArrayOf(0x68, 0xCE.toByte(), 0x3C, 0x80.toByte())
        assertTrue(Csd.nalEquivalent(pps, pps + byteArrayOf(0, 0)))
    }
}
