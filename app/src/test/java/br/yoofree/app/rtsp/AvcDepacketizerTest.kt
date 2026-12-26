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

    // ------------------------------------------------- issue #28 (sem marker)

    @Test
    fun `sem marker o access unit fecha na troca de timestamp`() {
        assertNull(rtp(byteArrayOf(0x65, 0x0A), marker = false, ts = 1000))
        val au = rtp(byteArrayOf(0x41, 0x0B), marker = false, ts = 3033)
        assertEquals(listOf(byteArrayOf(0x65, 0x0A).toList()), au!!.nals.map { it.toList() })
        assertEquals(1000L, au.rtpTimestamp)
    }

    @Test
    fun `camera sem marker produz um au por timestamp`() {
        // SPS/PPS na mesma ts agrupam num AU so; o IDR na ts seguinte abre outro.
        assertNull(rtp(byteArrayOf(0x67, 0x01), marker = false, ts = 1000))
        assertNull(rtp(byteArrayOf(0x68, 0x02), marker = false, ts = 1000))
        val idr = rtp(byteArrayOf(0x65, 0x03), marker = false, ts = 3033)
        assertEquals(2, idr!!.nals.size)
        assertEquals(1000L, idr.rtpTimestamp)
        val next = rtp(byteArrayOf(0x41, 0x04), marker = false, ts = 3066)
        assertEquals(1, next!!.nals.size)
        assertEquals(3033L, next.rtpTimestamp)
    }

    @Test
    fun `fu incompleto na fronteira de timestamp nao vaza no proximo`() {
        assertNull(rtp(fuPayload(start = true, end = false, nri = 3, type = 5, data = "ABC".toByteArray()), marker = false, ts = 1000))
        assertNull(rtp(byteArrayOf(0x41, 0x0C), marker = false, ts = 3033))
        // Continuacao do FU que morreu na fronteira: descartada (buffer limpo),
        // em vez de somar no proximo fragmento.
        assertNull(rtp(fuPayload(start = false, end = false, nri = 3, type = 5, data = "LIXO".toByteArray()), marker = false, ts = 3033))
        val au = rtp(fuPayload(start = true, end = true, nri = 3, type = 1, data = "XY".toByteArray()), marker = true, ts = 3033)
        assertEquals(2, au!!.nals.size)
        // NAL reconstruido do FU limpo: header (nri 3, tipo 1) + "XY".
        assertEquals(0x61.toByte(), au.nals[1][0])
        assertEquals("XY".toByteArray().toList(), au.nals[1].drop(1).toList())
    }

    @Test
    fun `au fechado por marker na ts nova sai antes do au novo`() {
        // Camera hibrida: marker em alguns pacotes. O AU anterior sai primeiro;
        // o AU novo (com marker) espera a proxima fronteira — ordem preservada.
        assertNull(rtp(byteArrayOf(0x65, 0x0A), marker = false, ts = 1000))
        val anterior = rtp(byteArrayOf(0x65, 0x0B), marker = true, ts = 3033)
        assertEquals(1000L, anterior!!.rtpTimestamp)
        val novo = rtp(byteArrayOf(0x65, 0x0C), marker = false, ts = 3066)
        assertEquals(3033L, novo!!.rtpTimestamp)
        assertEquals(listOf(byteArrayOf(0x65, 0x0B).toList()), novo.nals.map { it.toList() })
    }

    // ------------------------------------------------- issue #63 (NALs colados)

    @Test
    fun `fu-a com sps pps idr colados separa os nals e vira keyframe`() {
        val start = byteArrayOf(0, 0, 0, 1)
        val spsPayload = byteArrayOf(0x64, 0x00, 0x32, 0xAD.toByte(), 0xE0.toByte(), 0x50)
        val pps = byteArrayOf(0x28, 0xEE.toByte(), 0x3C, 0xB0.toByte())
        val idr = byteArrayOf(0x25, 0xB8.toByte(), 0x20, 0x01)
        val colados = spsPayload + start + pps + start + idr

        // Dois fragmentos como na camera real: o start leva o comeco, o end o resto.
        assertNull(rtp(fuPayload(start = true, end = false, nri = 1, type = 7, data = colados.copyOfRange(0, 10)), false))
        val au = rtp(fuPayload(start = false, end = true, nri = 1, type = 7, data = colados.copyOfRange(10, colados.size)), true)!!

        assertEquals(3, au.nals.size)
        assertEquals(listOf(7, 8, 5), au.nals.map { it[0].toInt() and 0x1F })
        assertEquals((byteArrayOf(0x27) + spsPayload).toList(), au.nals[0].toList())
        assertEquals(pps.toList(), au.nals[1].toList())
        assertEquals(idr.toList(), au.nals[2].toList())
    }

    @Test
    fun `nal unico colado separa sps pps idr`() {
        val start = byteArrayOf(0, 0, 0, 1)
        val colados = byteArrayOf(0x27, 0x64, 0x00, 0x32) + start + byteArrayOf(0x28, 0xEE.toByte()) +
            start + byteArrayOf(0x25, 0xB8.toByte())
        val au = rtp(colados, marker = true)
        assertEquals(listOf(7, 8, 5), au!!.nals.map { it[0].toInt() and 0x1F })
    }

    @Test
    fun `emulation prevention nao e confundida com start code`() {
        val nal = byteArrayOf(0x65, 0x00, 0x00, 0x03, 0x01, 0xAA.toByte())
        val au = rtp(nal, marker = true)
        assertEquals(listOf(nal.toList()), au!!.nals.map { it.toList() })
    }
}
