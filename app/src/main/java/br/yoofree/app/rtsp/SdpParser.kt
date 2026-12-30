package br.yoofree.app.rtsp

/**
 * Informacoes do SDP usadas pelo cliente: URLs das trilhas, payload types e
 * codec de video (rtpmap + sprop-parameter-sets). Parser pequeno e sem rede
 * para poder ser testado no JVM.
 */
data class SdpInfo(
    val videoUrl: String?,
    val audioUrl: String?,
    val videoPts: Set<Int>,
    val audioPts: Set<Int>,
    /** "AVC" ou "HEVC" quando o rtpmap/sprop deixam claro; senao null. */
    val videoCodec: String?,
    val sps: ByteArray?,
    val pps: ByteArray?,
    val vps: ByteArray?,
    /** Taxa do audio G.711 no rtpmap (ex.: PCMA/16000 -> 16000); null se ausente. */
    val audioRate: Int? = null,
)

object SdpParser {

    fun parse(sdp: String, base: String, host: String, port: Int): SdpInfo {
        var section = ""
        var videoControl: String? = null
        var audioControl: String? = null
        val videoPts = LinkedHashSet<Int>()
        val audioPts = LinkedHashSet<Int>()
        val rtpmap = HashMap<Int, String>()
        var videoCodec: String? = null
        var sps: ByteArray? = null
        var pps: ByteArray? = null
        var vps: ByteArray? = null
        var audioRate: Int? = null

        for (raw in sdp.lineSequence()) {
            val line = raw.trim()
            when {
                line.startsWith("m=video ") -> {
                    section = "video"
                    val parts = line.split(Regex("\\s+"))
                    // m=video <porta> <proto> <pt> [<pt>...]
                    parts.drop(3).mapNotNull { it.toIntOrNull() }.forEach { videoPts.add(it) }
                }
                line.startsWith("m=audio ") -> {
                    section = "audio"
                    val parts = line.split(Regex("\\s+"))
                    parts.drop(3).mapNotNull { it.toIntOrNull() }.forEach { audioPts.add(it) }
                }
                line.startsWith("a=rtpmap:") -> {
                    val m = Regex("^a=rtpmap:(\\d+)\\s+([^/\\s]+)(?:/(\\d+))?", RegexOption.IGNORE_CASE)
                        .find(line) ?: continue
                    val pt = m.groupValues[1].toIntOrNull() ?: continue
                    val enc = m.groupValues[2].uppercase()
                    rtpmap[pt] = enc
                    val clock = m.groupValues.getOrNull(3)?.toIntOrNull()
                    if (section == "audio" && (enc == "PCMA" || enc == "PCMU" || enc == "G711") &&
                        clock != null && audioRate == null
                    ) {
                        audioRate = clock
                    }
                    if (section == "video" && videoCodec == null) {
                        videoCodec = when (enc) {
                            "H264", "AVC", "X264" -> "AVC"
                            "H265", "HEVC" -> "HEVC"
                            else -> null
                        }
                    }
                }
                line.startsWith("a=control:") -> {
                    val target = line.removePrefix("a=control:").trim()
                    val url = absoluteUrl(target, base, host, port)
                    if (section == "video" && videoControl == null) videoControl = url
                    if (section == "audio" && audioControl == null) audioControl = url
                }
                line.startsWith("a=fmtp:") -> {
                    // sprop-parameter-sets=<sps>,<pps> (AVC); sprop-vps/sps/pps (HEVC)
                    Regex("sprop-parameter-sets=([^;\\s]+)").find(line)?.let {
                        val parts = it.groupValues[1].split(',')
                        if (parts.size >= 2) {
                            sps = decode(parts[0])
                            pps = decode(parts[1])
                            if (videoCodec == null && sps != null) videoCodec = codecFromNal(sps!!)
                        }
                    }
                    Regex("(?:^|[;\\s])sprop-vps=([^;\\s]+)").find(line)?.let {
                        vps = decode(it.groupValues[1])
                    }
                    Regex("(?:^|[;\\s])sprop-sps=([^;\\s]+)").find(line)?.let {
                        sps = decode(it.groupValues[1])
                        if (videoCodec == null && sps != null) videoCodec = codecFromNal(sps!!)
                    }
                    Regex("(?:^|[;\\s])sprop-pps=([^;\\s]+)").find(line)?.let {
                        pps = decode(it.groupValues[1])
                    }
                }
            }
        }

        // Se o SDP listou so um PT de video e o rtpmap veio, ok; se faltou
        // m=video, usa os PTs que tem rtpmap de video.
        if (videoPts.isEmpty()) {
            for ((pt, enc) in rtpmap) {
                if (enc == "H264" || enc == "H265" || enc == "HEVC" || enc == "AVC") videoPts.add(pt)
            }
        }
        if (audioPts.isEmpty()) {
            for ((pt, enc) in rtpmap) {
                if (enc.startsWith("PCMA") || enc.startsWith("PCMU") || enc == "G711") audioPts.add(pt)
            }
        }
        return SdpInfo(
            videoUrl = videoControl,
            audioUrl = audioControl,
            videoPts = videoPts,
            audioPts = audioPts,
            videoCodec = videoCodec,
            sps = sps,
            pps = pps,
            vps = vps,
            audioRate = audioRate,
        )
    }

    /** Base64 padrao (RFC 4648) sem depender de android.util (testavel no JVM). */
    private fun decode(v: String): ByteArray? = runCatching {
        val clean = v.trim().trim('"')
        val table = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
        val out = java.io.ByteArrayOutputStream()
        var buffer = 0
        var bits = 0
        for (ch in clean) {
            if (ch == '=') break
            val idx = table.indexOf(ch)
            if (idx < 0) continue
            buffer = (buffer shl 6) or idx
            bits += 6
            if (bits >= 8) {
                bits -= 8
                out.write((buffer shr bits) and 0xFF)
            }
        }
        if (out.size() == 0) null else out.toByteArray()
    }.getOrNull()

    private fun codecFromNal(nal: ByteArray): String? {
        if (nal.isEmpty()) return null
        val b = nal[0].toInt() and 0xFF
        return when {
            (b and 0x1F) == 7 || (b and 0x1F) == 8 -> "AVC"
            ((b ushr 1) and 0x3F) in 32..34 -> "HEVC"
            else -> null
        }
    }

    private fun absoluteUrl(control: String, base: String, host: String, port: Int): String? {
        if (control.isEmpty() || control == "*") return null
        val authority = if (port == 554) host else "$host:$port"
        return when {
            control.startsWith("rtsp://", ignoreCase = true) -> control
            control.startsWith("/") -> "rtsp://$authority$control"
            else -> base.trimEnd('/') + "/" + control.trimStart('/')
        }
    }
}
