package br.yoofree.app.media

/**
 * Comparacao de CSD (SPS/PPS/VPS) para nao reconfigurar o decoder a cada IDR.
 *
 * Varias cameras reenviam SPS/PPS in-band junto de cada keyframe com bytes um
 * pouco diferentes (zeros de padding no fim, VUI etc), mas com os mesmos
 * parametros de decodificacao. Comparar byte a byte fazia o MediaCodec ser
 * recriado a cada ~4 s e a tela as vezes nem desenhava.
 */
internal object Csd {
    /** Remove zeros de padding no fim do NAL (nao fazem parte do RBSP). */
    fun normalized(nal: ByteArray): ByteArray {
        var end = nal.size
        while (end > 1 && nal[end - 1] == 0.toByte()) end--
        return if (end == nal.size) nal else nal.copyOf(end)
    }

    /**
     * SPS AVC equivalente: bytes normalizados iguais ou mesmos parametros
     * essenciais (perfil, constraints, nivel e dimensoes visiveis).
     */
    fun avcSpsEquivalent(current: ByteArray, incoming: ByteArray): Boolean {
        val a = normalized(current)
        val b = normalized(incoming)
        if (a.contentEquals(b)) return true
        val ka = avcSpsKey(a) ?: return false
        val kb = avcSpsKey(b) ?: return false
        return ka == kb
    }

    fun nalEquivalent(current: ByteArray, incoming: ByteArray): Boolean =
        normalized(current).contentEquals(normalized(incoming))

    private fun avcSpsKey(sps: ByteArray): String? {
        if (sps.size < 4) return null
        val dims = avcDimensions(sps) ?: return null
        val profile = sps[1].toInt() and 0xFF
        val constraints = sps[2].toInt() and 0xFF
        val level = sps[3].toInt() and 0xFF
        return "$profile/$constraints/$level/${dims.first}x${dims.second}"
    }
}
