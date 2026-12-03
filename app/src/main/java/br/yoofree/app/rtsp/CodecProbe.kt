package br.yoofree.app.rtsp

/**
 * Descobre, pelos primeiros pacotes RTP, se a camera manda H.265 (HEVC) ou
 * H.264 (AVC). O app so decodifica HEVC; quando a camera manda AVC o
 * depacketizer entrega lixo, o MediaCodec "configura" e nunca produz imagem —
 * tela preta com audio tocando (issues #7, #15, #16) — sem nenhum erro no log.
 * Este probe existe para o relatorio dizer qual dos dois chegou.
 *
 * A classificacao usa os headers que NAO colidem entre os dois formatos:
 *
 *  - H.264 SPS 0x67 / PPS 0x68 / IDR 0x65 → em HEVC seriam tipos reservados
 *    (51, 52, 50), entao so podem ser AVC.
 *  - HEVC VPS 0x40 / SPS 0x42 / PPS 0x44 → em H.264 seriam tipos 0, 2 e 4
 *    (nenhum deles aparece no inicio de um stream real).
 *  - FU: H.264 usa o tipo 28 (0x5C/0x7C), HEVC usa 49 (0x62).
 *
 * Nada aqui muda o comportamento do player: o probe so conta votos e devolve
 * um veredito uma vez.
 */
class CodecProbe(private val minVotes: Int = 6) {

    enum class Codec { HEVC, AVC, UNKNOWN }

    var verdict: Codec = Codec.UNKNOWN
        private set

    private var hevcVotes = 0
    private var avcVotes = 0

    /** Alimenta com o primeiro byte do payload RTP. Devolve o veredito na 1a vez. */
    fun observe(firstByte: Int, length: Int): Codec? {
        if (verdict != Codec.UNKNOWN || length < 1) return null
        val b = firstByte and 0xFF
        when {
            b == 0x67 || b == 0x68 || b == 0x65 -> avcVotes += 2
            b == 0x40 || b == 0x42 || b == 0x44 -> hevcVotes += 2
            b == 0x5C || b == 0x7C -> avcVotes += 3 // FU-A
            b == 0x62 -> hevcVotes += 3 // FU HEVC
            (b ushr 1) and 0x3F == 49 -> hevcVotes += 1
            b and 0x1F == 28 -> avcVotes += 1
        }
        val leader = maxOf(hevcVotes, avcVotes)
        if (leader < minVotes) return null
        verdict = if (hevcVotes > avcVotes) Codec.HEVC else Codec.AVC
        return verdict
    }
}
