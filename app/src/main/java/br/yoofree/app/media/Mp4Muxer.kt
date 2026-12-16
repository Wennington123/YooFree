package br.yoofree.app.media

import java.io.ByteArrayOutputStream
import java.io.File
import java.io.RandomAccessFile

/**
 * Muxer MP4 proprio para HEVC e H.264 (uma faixa de video, moov no fim).
 *
 * Feito na mao porque o MediaMuxer do Android crasha nativamente com HEVC em
 * alguns aparelhos (Samsung). Aqui controlamos os boxes e escrevemos direto.
 */
class Mp4Muxer(
    private val file: File,
    private val sps: ByteArray,
    private val pps: ByteArray,
    private val avc: Boolean = false,
    private val vps: ByteArray? = null,
    private val width: Int = 1920,
    private val height: Int = 1080,
    private val startAtKeyframe: Boolean = true,
    private val onError: (String) -> Unit = {}
) {
    /** true = descarta AUs ate o primeiro keyframe (evita artifacts no inicio). */
    @Volatile private var awaitingKeyframe = startAtKeyframe
    /** Largura/altura reais do SPS quando da para ler (AVC); senao, o default. */
    private val dims = if (avc) avcDimensions(sps) else null
    private val vWidth get() = dims?.first ?: width
    private val vHeight get() = dims?.second ?: height

    private val out: RandomAccessFile
    private val sizes = ArrayList<Int>()
    private val times = ArrayList<Long>()
    private val syncs = ArrayList<Int>()
    private val mdatDataStart: Long
    private var firstTs = -1L
    private var closed = false

    var sampleCount = 0
        private set

    init {
        file.parentFile?.mkdirs()
        out = RandomAccessFile(file, "rw")
        out.setLength(0)
        out.write(
            box(
                "ftyp",
                "isom".toByteArray() + u32(0x200) +
                    "isom".toByteArray() + "iso2".toByteArray() +
                    (if (avc) "avc1" else "hvc1").toByteArray() + "mp41".toByteArray()
            )
        )
        out.write(u32(0)) // tamanho do mdat (corrigido no fim)
        out.write("mdat".toByteArray())
        mdatDataStart = out.filePointer
    }

    /** Chamado quando a sessao reconecta: espera o proximo IDR para continuar. */
    fun waitForNextKeyframe() {
        awaitingKeyframe = true
    }

    fun addAccessUnit(nals: List<ByteArray>, ptsUs: Long) {
        if (closed) return
        val key = isKeyframe(nals)
        if (awaitingKeyframe) {
            if (!key) return
            awaitingKeyframe = false
        }
        val chunk = buildSample(nals) ?: return
        sizes.add(chunk.size)
        if (firstTs < 0) firstTs = ptsUs
        var ts = (ptsUs - firstTs) * TS / 1_000_000L
        if (times.isNotEmpty() && ts <= times.last()) ts = times.last() + 1
        times.add(ts)
        if (key) syncs.add(sizes.size)
        try {
            out.write(chunk)
            sampleCount++
        } catch (t: Throwable) {
            onError("gravacao: ${t.message}")
        }
    }

    /** Junta os NALs do access unit em length-prefixed, sem os parametros (vao no hvcC/avcC). */
    private fun buildSample(nals: List<ByteArray>): ByteArray? {
        val baos = ByteArrayOutputStream()
        for (nal in nals) {
            if (nal.size < 2) continue
            if (avc) {
                // SPS (7), PPS (8) e AUD (9) vao no avcC / nao fazem parte da amostra.
                val type = nal[0].toInt() and 0x1F
                if (type == 7 || type == 8 || type == 9) continue
            } else {
                val type = (nal[0].toInt() ushr 1) and 0x3F
                if (type == 32 || type == 33 || type == 34) continue
            }
            baos.write(u32(nal.size.toLong()))
            baos.write(nal)
        }
        val data = baos.toByteArray()
        return if (data.isEmpty()) null else data
    }

    private fun isKeyframe(nals: List<ByteArray>): Boolean {
        for (nal in nals) {
            if (nal.size < 2) continue
            if (avc) {
                if ((nal[0].toInt() and 0x1F) == 5) return true
            } else {
                val type = (nal[0].toInt() ushr 1) and 0x3F
                if (type in 16..21) return true
            }
        }
        return false
    }

    fun stop(): String? {
        if (closed) return null
        closed = true
        return try {
            val mdatEnd = out.filePointer
            // box mdat = 8 bytes de cabecalho (size + type) + dados
            out.seek(mdatDataStart - 8)
            out.write(u32(mdatEnd - mdatDataStart + 8))
            out.seek(mdatEnd)
            out.write(buildMoov())
            out.close()
            null
        } catch (t: Throwable) {
            runCatching { out.close() }
            "fechar mp4: ${t.message}"
        }
    }

    val fileBytes: Long get() = file.length()

    // ---------------- montagem dos boxes ----------------

    private fun buildMoov(): ByteArray {
        val duration = times.lastOrNull() ?: 0L

        val config = if (avc) avcCBox() else hvcCBox()

        val visual = ByteArrayOutputStream()
        visual.write(ByteArray(6))
        visual.write(u16(1))
        visual.write(ByteArray(16))
        visual.write(u16(vWidth))
        visual.write(u16(vHeight))
        visual.write(u32(0x00480000))
        visual.write(u32(0x00480000))
        visual.write(u32(0))
        visual.write(u16(1))
        visual.write(ByteArray(32))
        visual.write(u16(0x0018))
        visual.write(u16(0xFFFF))
        visual.write(config)

        val entry = if (avc) "avc1" else "hvc1"
        val stsd = fullBox("stsd", 0, 0, u32(1) + box(entry, visual.toByteArray()))

        // stts com run-length
        val entries = ArrayList<Pair<Int, Long>>()
        for (i in times.indices) {
            val d = if (i + 1 < times.size) times[i + 1] - times[i] else (times.getOrNull(i) ?: 3000L) - (times.getOrNull(i - 1) ?: 0L)
            val delta = if (d <= 0) 3000L else d
            if (entries.isNotEmpty() && entries.last().second == delta) {
                entries[entries.size - 1] = entries.last().first + 1 to delta
            } else {
                entries.add(1 to delta)
            }
        }
        val sttsBaos = ByteArrayOutputStream()
        sttsBaos.write(u32(entries.size.toLong()))
        for ((count, delta) in entries) {
            sttsBaos.write(u32(count.toLong())); sttsBaos.write(u32(delta))
        }
        val stts = fullBox("stts", 0, 0, sttsBaos.toByteArray())

        val stsc = fullBox("stsc", 0, 0, u32(1) + u32(1) + u32(sizes.size.toLong()) + u32(1))

        val stszBaos = ByteArrayOutputStream()
        stszBaos.write(u32(0)); stszBaos.write(u32(sizes.size.toLong()))
        for (s in sizes) stszBaos.write(u32(s.toLong()))
        val stsz = fullBox("stsz", 0, 0, stszBaos.toByteArray())

        val stco = fullBox("stco", 0, 0, u32(1) + u32(mdatDataStart))

        val stssBaos = ByteArrayOutputStream()
        stssBaos.write(u32(syncs.size.toLong()))
        for (s in syncs) stssBaos.write(u32(s.toLong()))
        val stss = fullBox("stss", 0, 0, stssBaos.toByteArray())

        val stbl = box("stbl", stsd + stts + stsc + stsz + stco + stss)
        val dinf = box("dinf", fullBox("dref", 0, 0, u32(1) + fullBox("url ", 0, 1, ByteArray(0))))
        val vmhd = fullBox("vmhd", 0, 1, u16(0) + u16(0) + u16(0) + u16(0))
        val minf = box("minf", vmhd + dinf + stbl)

        val mdhd = fullBox("mdhd", 0, 0, u32(0) + u32(0) + u32(TS) + u32(duration) + u16(0x55C4) + u16(0))
        val hdlr = fullBox("hdlr", 0, 0, u32(0) + "vide".toByteArray() + ByteArray(12) + "VideoHandler\u0000".toByteArray())
        val mdia = box("mdia", mdhd + hdlr + minf)

        val durMs = duration * 1000 / TS
        val matrix = matrix()
        val tkhd = fullBox(
            "tkhd", 0, 7,
            u32(0) + u32(0) + u32(1) + u32(0) + u32(durMs) + ByteArray(8) +
                u16(0) + u16(0) + u16(0) + u16(0) + matrix +
                u32((vWidth.toLong() shl 16)) + u32((vHeight.toLong() shl 16))
        )
        val trak = box("trak", tkhd + mdia)

        val mvhd = fullBox(
            "mvhd", 0, 0,
            u32(0) + u32(0) + u32(1000) + u32(durMs) + u32(0x10000) + u16(0x100) +
                ByteArray(10) + matrix + ByteArray(24) + u32(2)
        )
        return box("moov", mvhd + trak)
    }

    /** Box hvcC: VPS/SPS/PPS + perfil HEVC extraido do SPS. */
    private fun hvcCBox(): ByteArray {
        val v = requireNotNull(vps) { "HEVC sem VPS" }
        val hvcc = ByteArrayOutputStream()
        hvcc.write(1)
        val ptl = ByteArray(12)
        System.arraycopy(sps, 3, ptl, 0, 12.coerceAtMost(sps.size - 3))
        hvcc.write(ptl)
        hvcc.write(u16(0xF000))
        hvcc.write(0xFC)
        hvcc.write(0xFC or 1)
        hvcc.write(0xF8)
        hvcc.write(0xF8)
        hvcc.write(u16(0))
        val subLayerByte = if (sps.size > 2) sps[2].toInt() and 0xFF else 0
        val numLayers = ((subLayerByte shr 3) and 0x07) + 1
        val nested = subLayerByte and 1
        hvcc.write((numLayers and 7) shl 3 or (nested shl 2) or 3)
        hvcc.write(3)
        for ((type, nal) in listOf(32 to v, 33 to sps, 34 to pps)) {
            hvcc.write(0x80 or type)
            hvcc.write(u16(1))
            hvcc.write(u16(nal.size))
            hvcc.write(nal)
        }
        return box("hvcC", hvcc.toByteArray())
    }

    /** Box avcC: perfil/nivel do SPS + SPS/PPS (ISO/IEC 14496-15). */
    private fun avcCBox(): ByteArray {
        val avcc = ByteArrayOutputStream()
        avcc.write(1) // configurationVersion
        avcc.write(if (sps.size > 1) sps[1].toInt() and 0xFF else 0x42) // AVCProfileIndication
        avcc.write(if (sps.size > 2) sps[2].toInt() and 0xFF else 0xE0) // profile_compatibility
        avcc.write(if (sps.size > 3) sps[3].toInt() and 0xFF else 0x1F) // AVCLevelIndication
        avcc.write(0xFF) // 6 bits reservados + lengthSizeMinusOne = 3
        avcc.write(0xE1) // 3 bits reservados + numOfSequenceParameterSets = 1
        avcc.write(u16(sps.size))
        avcc.write(sps)
        avcc.write(1) // numOfPictureParameterSets
        avcc.write(u16(pps.size))
        avcc.write(pps)
        return box("avcC", avcc.toByteArray())
    }

    private fun matrix(): ByteArray {
        val baos = ByteArrayOutputStream()
        for (v in intArrayOf(0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)) baos.write(u32(v.toLong()))
        return baos.toByteArray()
    }

    private fun box(type: String, payload: ByteArray): ByteArray =
        u32((8 + payload.size).toLong()) + type.toByteArray() + payload

    private fun fullBox(type: String, version: Int, flags: Int, payload: ByteArray): ByteArray =
        box(type, byteArrayOf(version.toByte()) + byteArrayOf(((flags shr 16) and 0xFF).toByte(), ((flags shr 8) and 0xFF).toByte(), (flags and 0xFF).toByte()) + payload)

    private fun u32(v: Long): ByteArray = byteArrayOf(
        ((v shr 24) and 0xFF).toByte(), ((v shr 16) and 0xFF).toByte(),
        ((v shr 8) and 0xFF).toByte(), (v and 0xFF).toByte()
    )

    private fun u16(v: Int): ByteArray = byteArrayOf(((v shr 8) and 0xFF).toByte(), (v and 0xFF).toByte())

    private companion object {
        const val TS = 90_000L
    }
}
