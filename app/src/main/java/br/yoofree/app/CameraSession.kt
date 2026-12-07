package br.yoofree.app

import android.content.Context
import br.yoofree.app.R
import android.view.Surface
import br.yoofree.app.media.AudioPlayer
import br.yoofree.app.media.Mp4Muxer
import br.yoofree.app.media.VideoDecoder
import br.yoofree.app.rtsp.RtspClient
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Junta cliente RTSP + decoder + audio + muxer MP4 numa sessao so. */
class CameraSession(
    private val context: Context,
    host: String,
    port: Int = 554,
    password: String = "",
    private val onState: (String) -> Unit
) : RtspClient.Listener {

    private val res = context.resources
    private val displayHost = if (port == 554) host else "$host:$port"
    private val client = RtspClient(host, port, password = password, listener = this)
    private val decoder = VideoDecoder { onState(res.getString(R.string.status_error, it)) }
    private val audio = AudioPlayer()
    private var muxer: Mp4Muxer? = null
    @Volatile private var sawError = false

    private var vps: ByteArray? = null
    private var sps: ByteArray? = null
    private var pps: ByteArray? = null
    /** true = camera manda H.264; false = HEVC (decidido pelo CodecProbe). */
    @Volatile private var avc = false

    /** Avisa a UI no primeiro frame realmente decodificado (badge AO VIVO). */
    var onFirstFrame: (() -> Unit)? = null
    @Volatile private var firstFrameSent = false

    init {
        decoder.onFirstFrame = {
            if (!firstFrameSent) {
                firstFrameSent = true
                onFirstFrame?.invoke()
            }
        }
    }
    /** Stream caiu: some o badge AO VIVO ate voltar. */
    var onLost: (() -> Unit)? = null
    /** A sessao acabou de vez (desistiu ou o usuario desligou): libera tudo. */
    var onEnded: (() -> Unit)? = null

    fun connect() {
        sawError = false
        firstFrameSent = false
        onState(res.getString(R.string.status_connecting, displayHost))
        decoder.start()
        client.start()
    }

    fun disconnect() {
        client.stop()
        stopRecording()
        decoder.stop()
        audio.release()
    }

    fun setSurface(surface: Surface?) {
        decoder.setSurface(surface)
    }

    fun setAudioEnabled(enabled: Boolean) {
        audio.enabled = enabled
        if (!enabled) audio.release()
    }

    fun ptz(command: String) = client.sendPtz(command)

    /** App em segundo plano segura as tentativas de reconexao (bateria). */
    fun setRetryAllowed(allowed: Boolean) = client.setRetryAllowed(allowed)

    override fun onAudio(payload: ByteArray, payloadType: Int, rtpTimestamp: Long) {
        audio.feed(payload, payloadType, rtpTimestamp)
    }

    override fun onVideoCodec(avc: Boolean, sps: ByteArray?, pps: ByteArray?, vps: ByteArray?) {
        this.avc = avc
        this.vps = vps
        this.sps = sps
        this.pps = pps
        decoder.setCodec(avc)
        // Nem toda camera manda SPS/PPS no fluxo; quando o SDP anuncia
        // (sprop-parameter-sets), o decoder ja pode configurar antes do 1o AU.
        if (sps != null && pps != null) decoder.setCsd(sps, pps, vps)
    }

    override fun onPtzResult(code: Int, command: String) {
        // STOP/ZOOM_STOP: cameras que nao conhecem o comando podem recusar; o
        // log ja registrou a resposta — nao precisa assustar quem usa.
        if (code < 400 || command == "STOP" || command == "ZOOM_STOP") return
        onState(res.getString(R.string.status_ptz_refused, command, code))
    }

    fun isRecording(): Boolean = muxer != null

    fun toggleRecording(): Boolean {
        val current = muxer
        if (current != null) {
            val error = current.stop()
            val samples = current.sampleCount
            val file = current.fileBytes
            muxer = null
            onState(
                if (error != null) res.getString(R.string.status_recording_failed, error)
                else res.getString(
                    R.string.status_recording_saved,
                    samples,
                    (file / 1024).toInt(),
                )
            )
            return false
        }
        val v = vps
        val s = sps
        val p = pps
        val csdOk = if (avc) s != null && p != null else v != null && s != null && p != null
        if (!csdOk) {
            onState(res.getString(R.string.status_wait_video))
            return false
        }
        val dir = File(context.getExternalFilesDir(null), "YooFree").apply { mkdirs() }
        val name = "YooFree_" + SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date()) + ".mp4"
        return try {
            muxer = Mp4Muxer(
                File(dir, name), s!!, p!!, avc = avc, vps = v, onError = { onState(it) }
            )
            onState(res.getString(R.string.status_recording, name))
            true
        } catch (t: Throwable) {
            muxer = null
            onState(res.getString(R.string.status_recording_error, t.message ?: ""))
            false
        }
    }

    private fun stopRecording() {
        muxer?.stop()
        muxer = null
    }

    override fun onConnected() {
        firstFrameSent = false
        decoder.restartStream()
        onState(res.getString(R.string.status_connected))
    }

    /** Queda da sessao: o RtspClient ja vai tentar de novo sozinho. */
    override fun onStreamLost() {
        firstFrameSent = false
        onLost?.invoke()
    }

    override fun onRetryIn(delayMs: Long, attempt: Int, max: Int) {
        onLost?.invoke()
        onState(res.getString(R.string.status_reconnecting, (delayMs / 1000).toInt(), attempt, max))
    }

    override fun onGaveUp() {
        sawError = true
        onState(res.getString(R.string.status_gave_up))
    }

    override fun onAccessUnit(nals: List<ByteArray>, ptsUs: Long) {
        if (sps == null || pps == null || (!avc && vps == null)) {
            for (nal in nals) {
                if (nal.size < 2) continue
                if (avc) {
                    when (nal[0].toInt() and 0x1F) {
                        7 -> if (sps == null) sps = nal
                        8 -> if (pps == null) pps = nal
                    }
                } else {
                    when ((nal[0].toInt() ushr 1) and 0x3F) {
                        32 -> if (vps == null) vps = nal
                        33 -> if (sps == null) sps = nal
                        34 -> if (pps == null) pps = nal
                    }
                }
            }
        }
        decoder.feed(nals, ptsUs)
        muxer?.addAccessUnit(nals, ptsUs)
    }

    override fun onError(message: String, cause: Throwable?) {
        sawError = true
        // Sem quadro, sem selo "AO VIVO" - a tela pode estar preta.
        firstFrameSent = false
        onLost?.invoke()
        val text = if (cause is RtspClient.AuthRequired || message == "RTSP password required") {
            res.getString(R.string.status_password_required)
        } else {
            message
        }
        onState(res.getString(R.string.status_error, text))
    }

    override fun onDisconnected() {
        if (!sawError) onState(res.getString(R.string.status_disconnected))
        onEnded?.invoke()
    }
}

