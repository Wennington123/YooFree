package br.yoofree.app.rtsp

/** Um access unit de video remontado a partir dos pacotes RTP. */
data class AccessUnit(val nals: List<ByteArray>, val rtpTimestamp: Long)

/** Contrato comum entre o depacketizer HEVC e o H.264. */
interface VideoDepacketizer {
    fun onRtpPayload(payload: ByteArray, length: Int, marker: Boolean, ts: Long): AccessUnit?
}
