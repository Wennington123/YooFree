package br.yoofree.app.media

/**
 * Dimensoes do H.264 a partir do SPS (ITU-T H.264 7.3.2.1.1).
 *
 * O muxer precisa da largura/altura reais no stsd/tkhd; sem isso o arquivo
 * grava 1920x1080 fixo e alguns players esticam a imagem de cameras 720p.
 * Se o SPS nao puder ser lido, devolve null e o muxer usa o default dele.
 */
internal fun avcDimensions(sps: ByteArray): Pair<Int, Int>? {
    if (sps.size < 4) return null
    return try {
        // Remove bytes de emulation prevention (00 00 03 -> 00 00).
        val rbsp = unescape(sps)
        val r = Bits(rbsp)
        r.skip(8) // NAL header
        val profile = r.u(8)
        r.skip(8) // constraint flags
        r.skip(8) // level_idc
        r.ue() // seq_parameter_set_id
        var chromaFormat = 1
        if (profile in setOf(100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135)) {
            chromaFormat = r.ue()
            if (chromaFormat == 3) r.skip(1) // separate_colour_plane_flag
            r.ue() // bit_depth_luma_minus8
            r.ue() // bit_depth_chroma_minus8
            r.skip(1) // qpprime_y_zero_transform_bypass_flag
            if (r.u(1) == 1) return null // scaling matrix: raro, cai no default
        }
        r.ue() // log2_max_frame_num_minus4
        val pocType = r.ue()
        when (pocType) {
            0 -> r.ue() // log2_max_pic_order_cnt_lsb_minus4
            1 -> {
                r.skip(1) // delta_pic_order_always_zero_flag
                r.se() // offset_for_non_ref_pic
                r.se() // offset_for_top_to_bottom_field
                val cycle = r.ue()
                repeat(cycle) { r.se() }
            }
        }
        r.ue() // max_num_ref_frames
        r.skip(1) // gaps_in_frame_num_value_allowed_flag
        val widthMbs = r.ue() + 1
        val heightMapUnits = r.ue() + 1
        val frameMbsOnly = r.u(1)
        if (frameMbsOnly == 0) r.skip(1) // mb_adaptive_frame_field_flag
        r.skip(1) // direct_8x8_inference_flag
        var cropLeft = 0
        var cropRight = 0
        var cropTop = 0
        var cropBottom = 0
        if (r.u(1) == 1) {
            cropLeft = r.ue()
            cropRight = r.ue()
            cropTop = r.ue()
            cropBottom = r.ue()
        }
        val subWidthC = if (chromaFormat == 3) 1 else 2
        val subHeightC = if (chromaFormat == 1) 2 else 1
        val width = widthMbs * 16 - (cropLeft + cropRight) * subWidthC
        val height = (2 - frameMbsOnly) * heightMapUnits * 16 - (cropTop + cropBottom) * subHeightC
        if (width > 0 && height > 0) width to height else null
    } catch (_: Throwable) {
        null
    }
}

private fun unescape(nal: ByteArray): ByteArray {
    val out = ByteArray(nal.size)
    var n = 0
    var zeros = 0
    for (i in nal.indices) {
        val b = nal[i].toInt() and 0xFF
        if (zeros >= 2 && b == 0x03) {
            zeros = 0
            continue
        }
        out[n++] = nal[i]
        zeros = if (b == 0) zeros + 1 else 0
    }
    return out.copyOf(n)
}

private class Bits(private val data: ByteArray) {
    private var pos = 0

    fun u(n: Int): Int {
        var v = 0
        repeat(n) { v = (v shl 1) or bit() }
        return v
    }

    fun skip(n: Int) {
        pos += n
    }

    private fun bit(): Int {
        val byte = if (pos shr 3 < data.size) data[pos shr 3].toInt() else 0
        val b = (byte ushr (7 - (pos and 7))) and 1
        pos++
        return b
    }

    /** Exp-Golomb sem sinal. */
    fun ue(): Int {
        var zeros = 0
        while (bit() == 0) {
            zeros++
            if (zeros > 31) throw IllegalStateException("ue grande demais")
        }
        var v = 0
        repeat(zeros) { v = (v shl 1) or bit() }
        return (1 shl zeros) - 1 + v
    }

    /** Exp-Golomb com sinal. */
    fun se(): Int {
        val k = ue()
        return if (k % 2 == 1) (k + 1) / 2 else -(k / 2)
    }
}
