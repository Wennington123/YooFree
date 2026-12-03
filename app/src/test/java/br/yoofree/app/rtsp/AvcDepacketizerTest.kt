package br.yoofree.app.rtsp

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class AvcDepacketizerTest {

    private fun fuPayload(
        start: Boolean,
        end: Boolean,
        nri: Int,
        type: Int,
        data: ByteArray
    ): ByteArray {
        val p = ByteArray(2 + data.size)
        p[0] = ((nri shl 5) or 28).toByte() // FU-A indicator
        p[1] = (((if (start) 0x80 else 0) or (if (end) 0x40 else 0)) or type).toByte()
        data.copyInto(p, 2)
        return p
    }

    private fun stapA(vararg nals: ByteArray): ByteArray {
        var size = 1
        for (n in nals) size += 2 + n.size
        val p = ByteArray(size)
        var i = 0
        p[i++] = 24.toByte() // STAP-A
        for (n in nals) {
            p[i++] = (n.size ushr 8).toByte()
            p[i++] = n.size.toByte()
            n.copyInto(p, i)
            i += n.size
        }
        return p
    }

    private fun rtp(payload: ByteArray, marker: Boolean, ts: Long = 1000) =
        dep.onRtpPayload(payload, payload.size, marker, ts)

    private val dep = AvcDepacketizer()

    @Test
    fun `nal unico com marker vira access unit`() {
        val nal = byteArrayOf(0x65, 0x0A, 0x0B)
        val au = rtp(nal, marker = true)
        assertEquals(1, au!!.nals.size)
        assertEquals(0x65.toByte(), au.nals[0][0])
    }

    @Test
    fun `dois nals sem marker agrupam no marker final`() {
        dep.onRtpPayload(byteArrayOf(0x67, 0x01), 2, false, 1000)
        val au = dep.onRtpPayload(byteArrayOf(0x68, 0x02), 2, true, 1000)
        assertEquals(2, au!!.nals.size)
    }

    @Test
    fun `fu-a remonta nal com header reconstruido`() {
        assertNull(rtp(fuPayload(start = true, end = false, nri = 3, type = 5, data = "ABC".toByteArray()), false))
        val au = rtp(fuPayload(start = false, end = true, nri = 3, type = 5, data = "DEF".toByteArray()), true)
        val nal = au!!.nals.single()
        assertEquals(0x65.toByte(), nal[0]) // F=0, NRI=3, tipo 5 (IDR)
        assertEquals("ABCDEF".toByteArray().toList(), nal.drop(1).toList())
    }

    @Test
    fun `fu-a sem start e descartado e nao corrompe o fluxo`() {
        assertNull(rtp(fuPayload(start = false, end = false, nri = 3, type = 5, data = "LIXO".toByteArray()), false))
        assertNull(rtp(fuPayload(start = true, end = false, nri = 3, type = 5, data = "ABC".toByteArray()), false))
        val au = rtp(fuPayload(start = false, end = true, nri = 3, type = 5, data = "DEF".toByteArray()), true)
        assertEquals("ABCDEF".toByteArray().toList(), au!!.nals.single().drop(1).toList())
    }

    @Test
    fun `end sem start nao emite nal vazio`() {
        assertNull(rtp(fuPayload(start = false, end = true, nri = 3, type = 5, data = "XYZ".toByteArray()), true))
    }

    @Test
    fun `stap-a extrai os nals agregados`() {
        val sps = byteArrayOf(0x67, 0x42, 0x00, 0x1F)
        val pps = byteArrayOf(0x68, 0xCE.toByte(), 0x3C, 0x80.toByte())
        val au = rtp(stapA(sps, pps), marker = true)
        assertEquals(listOf(sps.toList(), pps.toList()), au!!.nals.map { it.toList() })
    }
}
