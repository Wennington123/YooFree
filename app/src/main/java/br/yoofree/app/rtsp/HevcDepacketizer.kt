package br.yoofree.app.rtsp

import java.io.ByteArrayOutputStream

/**
 * Depacketizer HEVC / H.265 sobre RTP (RFC 7798).
 *
 * A câmera Yoosee manda H.265 em unidades RTP com payload type dinamico:
 *  - tipo <= 47: NAL unit unico
 *  - tipo 48  : AP (aggregation packet)
 *  - tipo 49  : FU (fragmentation unit)
 *  - tipo 50  : PACI (ignorado)
 *
 * O bit marker do RTP indica o fim de um access unit. Nem toda camera seta o
 * bit (issue #28): nesses firmwares quem delimita o AU e a troca de timestamp
 * do RTP (RFC 7798 7.2.2) — timestamp novo = quadro novo.
 */
class HevcDepacketizer : VideoDepacketizer {

    private val au = ArrayList<ByteArray>()
    private var fu = ByteArrayOutputStream()
    /** Timestamp do AU sendo acumulado. */
    private var auTs = -1L

    override fun onRtpPayload(payload: ByteArray, length: Int, marker: Boolean, ts: Long): AccessUnit? {
        if (length < 2) return null

        // Timestamp novo = quadro novo (RFC 7798 7.2.2): fecha o AU pendente
        // sem depender do bit marker — firmware sem marker deixava a tela
        // preta "Conectado" para sempre (issue #28). Fragmento de FU que
        // atravessou a fronteira ficou sem final: descarta para nao vazar
        // no proximo.
        if (ts != auTs) {
            val flushed = if (au.isNotEmpty()) AccessUnit(au.toList(), auTs) else null
            au.clear()
            fu.reset()
            accumulate(payload, length, ts)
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
        val type = (payload[0].toInt() ushr 1) and 0x3F
        auTs = ts

        when {
            type <= 47 -> au.add(payload.copyOf(length))

            type == 48 -> { // AP: [size16][NAL]...
                var i = 2
                while (i + 2 <= length) {
                    val l = ((payload[i].toInt() and 0xFF) shl 8) or (payload[i + 1].toInt() and 0xFF)
                    i += 2
                    if (i + l > length) break
                    au.add(payload.copyOfRange(i, i + l))
                    i += l
                }
            }

            type == 49 -> { // FU: payload[0..1] header, payload[2] FU header, dados a partir de [3]
                val fuHeader = payload[2].toInt() and 0xFF
                val start = (fuHeader and 0x80) != 0
                val end = (fuHeader and 0x40) != 0
                val fuType = fuHeader and 0x3F
                if (start) {
                    fu = ByteArrayOutputStream()
                    val h0 = ((payload[0].toInt() and 0x81) or (fuType shl 1))
                    fu.write(h0)
                    fu.write(payload[1].toInt())
                }
                val coletando = start || fu.size() > 0
                if (!coletando) {
                    // Perdemos o primeiro fragmento (dessincronizou): descartar o
                    // pedaco. Acumular sem o start geraria NAL sem header e, no
                    // pior caso, um AU gigante que estoura o buffer do MediaCodec.
                } else if (length > 3) {
                    fu.write(payload, 3, length - 3)
                }
                if (end && fu.size() > 0) {
                    au.add(fu.toByteArray())
                    fu.reset()
                }
            }
        }
    }
}
