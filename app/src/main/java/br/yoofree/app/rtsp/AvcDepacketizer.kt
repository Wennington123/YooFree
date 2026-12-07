package br.yoofree.app.rtsp

import java.io.ByteArrayOutputStream

/**
 * Depacketizer H.264 / AVC sobre RTP (RFC 6184).
 *
 * A camera pode mandar:
 *  - tipo 1..23: NAL unit unico
 *  - tipo 24   : STAP-A (varios NALs agregados)
 *  - tipo 28   : FU-A (fragmentado)
 *  - tipo 29   : FU-B (fragmentado, com DON — raro em RTSP)
 *
 * O bit marker do RTP indica o fim de um access unit. Nem toda camera seta o
 * bit (issue #28: pacotes fluindo, tela preta "Conectado" para sempre e nenhum
 * access unit fechado). Nesses firmwares quem delimita o AU e a troca de
 * timestamp do RTP (RFC 6184 5.4.1): timestamp novo = quadro novo, o anterior
 * esta completo.
 */
class AvcDepacketizer : VideoDepacketizer {

    private val au = ArrayList<ByteArray>()
    private var fu = ByteArrayOutputStream()
    /** Timestamp do AU sendo acumulado. */
    private var auTs = -1L

    override fun onRtpPayload(payload: ByteArray, length: Int, marker: Boolean, ts: Long): AccessUnit? {
        if (length < 1) return null

        // Timestamp novo = quadro novo (RFC 6184 5.4.1): fecha o AU pendente
        // sem depender do bit marker — firmware sem marker deixava a tela
        // preta "Conectado" para sempre (issue #28). Fragmento de FU que
        // atravessou a fronteira ficou sem final: descarta para nao vazar
        // no proximo.
        if (ts != auTs) {
            val flushed = if (au.isNotEmpty()) AccessUnit(au.toList(), auTs) else null
            au.clear()
            fu.reset()
            accumulate(payload, length, ts)
            // O pacote atual entrou no AU novo: devolve o anterior e o novo
            // fecha na proxima fronteira (marker ou troca de ts).
            if (flushed != null) return flushed
        } else {
            accumulate(payload, length, ts)
        }

        if (marker && au.isNotEmpty()) {
            val out = AccessUnit(au.toList(), ts)
            au.clear()
            return out
        }
        return null
    }

    private fun accumulate(payload: ByteArray, length: Int, ts: Long) {
        val type = payload[0].toInt() and 0x1F
        auTs = ts

        when {
            type in 1..23 -> au.add(payload.copyOf(length))

            type == 24 -> { // STAP-A: [size16][NAL]...
                var i = 1
                while (i + 2 <= length) {
                    val l = ((payload[i].toInt() and 0xFF) shl 8) or (payload[i + 1].toInt() and 0xFF)
                    i += 2
                    if (l <= 0 || i + l > length) break
                    au.add(payload.copyOfRange(i, i + l))
                    i += l
                }
            }

            type == 28 || type == 29 -> { // FU-A / FU-B
                val fuHeader = if (type == 28) payload[1].toInt() and 0xFF else payload[2].toInt() and 0xFF
                val start = (fuHeader and 0x80) != 0
                val end = (fuHeader and 0x40) != 0
                val fuType = fuHeader and 0x1F
                val dataOffset = if (type == 28) 2 else 3
                if (start) {
                    fu = ByteArrayOutputStream()
                    // NAL header reconstruido: F|NRI do indicator + tipo do FU header.
                    fu.write((payload[0].toInt() and 0xE0) or fuType)
                }
                val coletando = start || fu.size() > 0
                if (coletando && length > dataOffset) {
                    fu.write(payload, dataOffset, length - dataOffset)
                }
                if (end && fu.size() > 0) {
                    au.add(fu.toByteArray())
                    fu.reset()
                }
            }
        }
    }
}
