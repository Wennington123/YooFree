package br.yoofree.app

import android.content.Context
import br.yoofree.app.R
import android.view.Surface
import br.yoofree.app.diag.YooLog
import br.yoofree.app.media.AudioPlayer
import br.yoofree.app.media.Mp4Muxer
import br.yoofree.app.media.VideoDecoder
import br.yoofree.app.net.OnvifPtz
import br.yoofree.app.rtsp.RtspClient
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Junta cliente RTSP + decoder + audio + muxer MP4 numa sessao so.
 *
 * [enablePtz] false = celula de grade (video puro): nem o probe ONVIF sai,
 * nem comando PTZ e enviado — 4 celulas nao devem gastar HTTP de patologia.
 */
class CameraSession(
    private val context: Context,
    private val host: String,
    port: Int = 554,
    password: String = "",
    username: String = "admin",
    path: String = "onvif1",
    private val ptzMode: String = "auto",
    private val enablePtz: Boolean = true,
    private val onState: (String) -> Unit
) : RtspClient.Listener {

    private val res = context.resources
    private val displayHost = if (port == 554) host else "$host:$port"
    private val client = RtspClient(
        host, port, path = path, password = password,
        username = username, listener = this
    )
    private val decoder = VideoDecoder { onState(res.getString(R.string.status_error, it)) }
    private val audio = AudioPlayer()
    private val onvif = OnvifPtz(host, username, password)
    @Volatile private var useOnvif = false
    private var muxer: Mp4Muxer? = null
    @Volatile private var sawError = false

    private var vps: ByteArray? = null
    private var sps: ByteArray? = null
    private var pps: ByteArray? = null
    private var csdLogged = false
    /** true = camera manda H.264; false = HEVC (decidido pelo SDP/CodecProbe). */
    @Volatile private var avc = false

    /** Avisa a UI no primeiro frame realmente decodificado (badge AO VIVO). */
    var onFirstFrame: (() -> Unit)? = null
    /** Dimensoes reais do quadro saindo do decoder (letterbox sem corte). */
    var onVideoSize: ((Int, Int) -> Unit)? = null
    @Volatile private var firstFrameSent = false

    init {
        decoder.onFirstFrame = {
            client.markFrameDecoded()
            if (!firstFrameSent) {
                firstFrameSent = true
                onFirstFrame?.invoke()
            }
        }
        decoder.onVideoSize = { w, h -> onVideoSize?.invoke(w, h) }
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
        when (ptzMode) {
            "rtsp" -> {
                useOnvif = false
                YooLog.add("INFO", "PTZ", "modo RTSP (SET_PARAMETER)")
            }
            "onvif" -> if (enablePtz) {
                useOnvif = true
                onvif.probe { ok -> if (!ok) useOnvif = false }
            }
            else -> if (enablePtz) onvif.probe { ok -> useOnvif = ok }
        }
    }

    fun disconnect() {
        client.stop()
        onvif.shutdown()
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

    fun ptz(command: String) {
        if (!enablePtz) return
        if (useOnvif) {
            onvif.send(command) {
                // ONVIF sumiu no meio da sessao: volta para o RTSP e repete o
                // comando (ex.: camera sem o servico na porta 5000).
                useOnvif = false
                YooLog.add("WARN", "PTZ", "ONVIF falhou em $command; usando RTSP")
                if (ptzMode != "onvif") client.sendPtz(command)
            }
        } else {
            client.sendPtz(command)
        }
    }

    /** App em segundo plano segura as tentativas de reconexao (bateria). */
    fun setRetryAllowed(allowed: Boolean) = client.setRetryAllowed(allowed)

    override fun onAudio(payload: ByteArray, payloadType: Int, rtpTimestamp: Long) {
        audio.feed(payload, payloadType, rtpTimestamp)
    }

    override fun onAudioRate(sampleRate: Int) {
        audio.setSampleRate(sampleRate)
    }

    override fun onVideoCodec(
        avc: Boolean,
        sps: ByteArray?,
        pps: ByteArray?,
        vps: ByteArray?,
        guessed: Boolean,
        source: String,
    ) {
        this.avc = avc
        this.vps = vps
        this.sps = sps
        this.pps = pps
        csdLogged = false
        YooLog.add(
            "INFO", "SES",
            "video ${if (avc) "AVC" else "HEVC"} (fonte=$source${if (guessed) ", palpite" else ""})" +
                " CSD=${if (sps != null && pps != null) "SDP" else "aguardando"} " +
                "SPS=${sps?.size ?: 0}B PPS=${pps?.size ?: 0}B VPS=${vps?.size ?: 0}B"
        )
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
                File(dir, name), s!!, p!!, avc = avc, vps = v,
                startAtKeyframe = true, onError = { onState(it) }
            )
            YooLog.add("INFO", "REC", "gravacao aberta; aguardando primeiro IDR")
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
        // Reconexao no meio de uma gravacao: o MP4 continua, mas so volta a
        // escrever no proximo keyframe (sem samples pre-IDR quebrados).
        muxer?.waitForNextKeyframe()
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
            var found = false
            for (nal in nals) {
                if (nal.size < 2) continue
                if (avc) {
                    when (nal[0].toInt() and 0x1F) {
                        7 -> if (sps == null) { sps = nal; found = true }
                        8 -> if (pps == null) { pps = nal; found = true }
                    }
                } else {
                    when ((nal[0].toInt() ushr 1) and 0x3F) {
                        32 -> if (vps == null) { vps = nal; found = true }
                        33 -> if (sps == null) { sps = nal; found = true }
                        34 -> if (pps == null) { pps = nal; found = true }
                    }
                }
            }
            if (found && !csdLogged && sps != null && pps != null) {
                csdLogged = true
                YooLog.add("INFO", "SES", "CSD recebido no fluxo (in-band)")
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

