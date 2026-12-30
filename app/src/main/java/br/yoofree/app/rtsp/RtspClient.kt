package br.yoofree.app.rtsp

import android.util.Log
import br.yoofree.app.diag.YooLog
import java.io.InputStream
import java.io.OutputStream
import java.math.BigInteger
import java.net.InetSocketAddress
import java.net.Socket
import java.net.SocketTimeoutException
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.concurrent.atomic.AtomicInteger

/**
 * Cliente RTSP minimo, feito sob medida para cameras Yoosee/GW.
 *
 * Essas cameras NAO falam RTSP padrao: o DESCRIBE responde 400 quando o cliente
 * manda Authorization Basic, entao players prontos nao conseguem ler o SDP. Mas
 * SETUP + PLAY funcionam sem autenticacao (ou com HTTP Digest, suportado aqui).
 * Aqui fazemos apenas o necessario.
 */
class RtspClient(
    private val host: String,
    private val port: Int = 554,
    private val path: String = "onvif1",
    private val password: String = "",
    private val username: String = "admin",
    private val listener: Listener
) {
    interface Listener {
        fun onConnected()
        fun onAccessUnit(nals: List<ByteArray>, ptsUs: Long)
        fun onError(message: String, cause: Throwable?)
        fun onDisconnected()

        /** A sessao caiu e vai ser refeita sozinha (nao e erro do usuario). */
        fun onStreamLost() {}

        /** Proxima tentativa em [delayMs]; [attempt] comeca em 1. */
        fun onRetryIn(delayMs: Long, attempt: Int, max: Int) {}

        /** Desistiu depois de [max] tentativas: a UI volta pro estado parado. */
        fun onGaveUp() {}

        /** Payload RTP de audio (G.711 etc). payloadType segue a RFC 3551. */
        fun onAudio(payload: ByteArray, payloadType: Int, rtpTimestamp: Long) {}

        /** Taxa de amostragem do audio anunciada no SDP (ex.: PCMA/16000 -> 16000). */
        fun onAudioRate(sampleRate: Int) {}

        /**
         * Codec do video decidido pelos primeiros pacotes: true = H.264 (AVC).
         * [sps]/[pps]/[vps] vem do SDP (sprop-parameter-sets) quando a camera
         * anuncia os parametros por la em vez de manda-los no fluxo.
         */
        fun onVideoCodec(
            avc: Boolean,
            sps: ByteArray? = null,
            pps: ByteArray? = null,
            vps: ByteArray? = null,
            guessed: Boolean = false,
            source: String = "",
        ) {}

        /**
         * Resposta ao ultimo PTZ (200 = aceito). [command] identifica qual
         * comando (UP, ZOOM_IN, STOP...) recebeu a resposta — um 200 OK so
         * prova que a requisicao foi aceita, nao que o motor girou.
         */
        fun onPtzResult(code: Int, command: String) {}
    }

    companion object {
        const val TAG = "YooFree-RTSP"
        private const val UA = "LibVLC/2.2.6 (LIVE555 Streaming Media v2016.02.22)"
        private const val RTP_CLOCK = 90_000L
        private const val PT_PCMU = 0
        private const val PT_PCMA = 8

        /** Mesma politica do cliente desktop (desktop/yoofree/rtsp.py). */
        const val MAX_ATTEMPTS = 5
        private const val RETRY_STEP_MS = 2_000L
        private const val MAX_RETRY_DELAY_MS = 10_000L
        /** Sessao que durou isso conta como "estava boa": zera o contador. */
        private const val STABLE_SESSION_MS = 30_000L
        /** Teto de pacotes guardados esperando o veredito de codec. */
        private const val MAX_PENDING_VIDEO = 48
        /** Sem nenhum access unit por isso: a sessao morreu, mesmo com TCP vivo. */
        private const val STALL_TIMEOUT_MS = 25_000L
        /** Pacotes de video sem fechar NENHUM access unit por isso (issue #28). */
        private const val NO_AU_TIMEOUT_MS = 10_000L
        private const val KEEP_ALIVE_MS = 10_000L
        /** Palpite de codec sem primeiro quadro: troca para o outro codec. */
        private const val GUESS_TIMEOUT_MS = 9_000L

        /** Perfil O-KAM/VeePai/QC12: portas 10554/10555, caminhos av0_*. */
        private val OKAM_PATHS = listOf(
            "/tcp/av0_0",
            "/udp/av0_0",
            "/tcp/av0_1",
            "/udp/av0_1",
            "/TCP/av0_0",
            "/UDP/av0_0",
        )

        /**
         * Caminhos RTSP usados por firmwares Yoosee/GW e por clones ONVIF.
         * O SETUP direto tenta os tres primeiros; se a camera fechar a conexao
         * sem responder (issue #19/#22), abrimos outra e seguimos a lista.
         */
        private val CANDIDATE_PATHS = listOf(
            "/onvif1/track1",
            "/onvif1",
            "/track1",
            "/live/ch0",
            "/videoMain",
            "/media/video1",
            "/h264/ch1/main/av_stream",
            "/cam/realmonitor?channel=1&subtype=0",
            "/Streaming/Channels/101",
            "/11",
            "/12",
        )
    }

    @Volatile private var running = false
    private val writeLock = Any()
    private val retryLock = Object()
    private var socket: Socket? = null
    private var input: InputStream? = null
    private var output: OutputStream? = null
    @Volatile private var session = ""
    private var cseq = 0
    @Volatile private var lastRequestCseq = -1
    @Volatile private var lastKeepAliveCseq = -1
    /** CSeq -> comando PTZ pendente de resposta (issue #29: casar CSeq com comando). */
    private val ptzByCseq = LinkedHashMap<Int, String>()
    private val ptzQueue = java.util.concurrent.ArrayBlockingQueue<String>(32)
    @Volatile private var ptzThread: Thread? = null
    /** Loga so o primeiro keepalive OK da sessao (senao inunda o relatorio). */
    @Volatile private var keepAliveOkLogged = false
    private var depacketizer: VideoDepacketizer = HevcDepacketizer()
    /** SPS/PPS/VPS anunciados no SDP (base64), usados como CSD inicial. */
    private var sdpSps: ByteArray? = null
    private var sdpPps: ByteArray? = null
    private var sdpVps: ByteArray? = null
    /** Pacotes recebidos antes do veredito do codec (reproduzidos em ordem). */
    private val pendingVideo = ArrayList<Triple<ByteArray, Boolean, Long>>()
    private var codecLocked = false
    /** Diz no relatorio se a camera manda H.265 ou H.264 (ver CodecProbe). */
    private var videoProbe = CodecProbe()
    private var firstPacketLogged = false
    private var firstTs = -1L
    private var auCount = 0
    private var firstAuLogged = false
    /** Codec/Pts do SDP (rtpmap + sprop) para nao depender so do probe. */
    @Volatile private var sdpCodec: CodecProbe.Codec? = null
    @Volatile private var sdpVideoPts: Set<Int> = emptySet()
    @Volatile private var sdpAudioPts: Set<Int> = emptySet()
    @Volatile private var sdpAudioRate: Int? = null
    @Volatile private var codecIsAvc = false
    @Volatile private var codecGuessed = false
    @Volatile private var frameDecoded = false
    private var codecLockedAt = 0L
    @Volatile private var lastVideoTarget = ""
    /** URL agregada da sessao (base do PLAY/TEARDOWN/keepalive). */
    @Volatile private var sessionUrl = ""
    /** Ultimo access unit de video recebido (0 = nenhum ainda). */
    @Volatile private var lastAuMs = 0L
    /** Ultimo pacote de video RTP (mesmo sem AU fechado) e o 1o da sessao. */
    @Volatile private var lastVideoPacketMs = 0L
    @Volatile private var firstVideoPacketMs = 0L
    /** Video fluindo sem nenhum access unit: avisa uma vez por sessao (#28). */
    @Volatile private var noAuWarned = false

    private val transports = listOf(
        "RTP/AVP/TCP;unicast;interleaved=0-1",
        "RTP/AVP/TCP;unicast;interleaved=0-1;mode=\"PLAY\"",
    )

    // Auth Digest (RFC 2617): aprendida no primeiro 401 e reusada nas proximas
    // requisicoes. Sem senha configurada, nada e enviado (comportamento antigo).
    @Volatile private var authHeader: String? = null
    /** Desafio Digest cru (realm/nonce/qop), usado para montar cada request. */
    @Volatile private var authChallenge: String? = null
    private val authNc = AtomicInteger(0)
    private val cnonce = BigInteger(64, SecureRandom()).toString(16)
    /** Firmware recusou GET_PARAMETER: passa a pingar com OPTIONS. */
    @Volatile private var keepAliveWithOptions = false

    /** Canais intercalados negociados no SETUP (a camera pode devolver outros). */
    @Volatile private var videoChannel = 0
    @Volatile private var audioChannel = 2

    private val cleanPath: String
        get() = path.trim().trimStart('/').ifEmpty { "onvif1" }

    private val baseUrl
        get() = if (port == 554) "rtsp://$host/$cleanPath" else "rtsp://$host:$port/$cleanPath"

    /** Chamado pelo CameraSession quando o decoder produz o primeiro quadro. */
    fun markFrameDecoded() {
        frameDecoded = true
    }

    fun start() {
        if (running) return
        running = true
        ptzThread = Thread(::ptzLoop, "rtsp-ptz").apply { isDaemon = true }.also { it.start() }
        Thread(::runLoop, "rtsp-client").apply { isDaemon = true }.start()
    }

    fun stop() {
        running = false
        ptzThread?.interrupt()
        synchronized(retryLock) { retryLock.notifyAll() }
        runCatching { socket?.close() }
    }

    /**
     * App em segundo plano: segura as tentativas de reconexao em vez de ficar
     * batendo na camera de 2 em 2 segundos no bolso de quem usa.
     */
    @Volatile private var retryAllowed = true

    fun setRetryAllowed(allowed: Boolean) {
        retryAllowed = allowed
        if (allowed) synchronized(retryLock) { retryLock.notifyAll() }
    }

    /**
     * Laco de vida da sessao: conecta, transmite e, quando cai, tenta de novo
     * com backoff de 2s a 10s (5 tentativas). Antes disso um "Socket closed"
     * deixava a tela parada no ultimo quadro para sempre e o app ainda dizia
     * "Conectado" (issues #4, #15, #16, #17).
     */
    private fun runLoop() {
        var attempt = 0
        try {
            while (running) {
                val startedAt = System.currentTimeMillis()
                try {
                    connectAndStream()
                    if (!running) break
                    YooLog.add("WARN", "RTSP", "stream caiu")
                    listener.onStreamLost()
                } catch (e: AuthRequired) {
                    // Senha errada nao melhora repetindo: para e pede a senha.
                    Log.e(TAG, "camera exige senha RTSP", e)
                    YooLog.add("ERROR", "RTSP", "camera exige senha RTSP (Digest)")
                    listener.onError("RTSP password required", e)
                    break
                } catch (t: Throwable) {
                    if (!running) {
                        // close() local: e o proprio app encerrando, nao falha.
                        YooLog.add("INFO", "SES", "sessao encerrada pelo app")
                        break
                    }
                    Log.e(TAG, "erro: ${t.message}", t)
                    YooLog.add("ERROR", "RTSP", "erro: ${t.message}")
                    listener.onError(t.message ?: t.javaClass.simpleName, t)
                } finally {
                    teardown()
                }

                if (!running) break
                // Sessao longa = a conexao estava boa; recomeca a contagem.
                if (System.currentTimeMillis() - startedAt > STABLE_SESSION_MS) attempt = 0
                attempt++
                if (attempt > MAX_ATTEMPTS) {
                    YooLog.add("WARN", "RTSP", "desisti apos $MAX_ATTEMPTS tentativas")
                    listener.onGaveUp()
                    break
                }
                val delay = minOf(RETRY_STEP_MS * attempt, MAX_RETRY_DELAY_MS)
                YooLog.add("INFO", "RTSP", "reconectando em ${delay / 1000}s ($attempt/$MAX_ATTEMPTS)")
                listener.onRetryIn(delay, attempt, MAX_ATTEMPTS)
                if (!waitBeforeRetry(delay)) break
            }
        } finally {
            running = false
            session = ""
            Log.i(TAG, "sessao encerrada")
            listener.onDisconnected()
        }
    }

    /** Espera o backoff; acorda na hora em stop()/volta do segundo plano. */
    private fun waitBeforeRetry(delayMs: Long): Boolean {
        val end = System.currentTimeMillis() + delayMs
        synchronized(retryLock) {
            while (running) {
                if (!retryAllowed) {
                    // Congela a contagem enquanto o app esta em segundo plano.
                    retryLock.wait(500)
                    continue
                }
                val left = end - System.currentTimeMillis()
                if (left <= 0) break
                retryLock.wait(minOf(left, 250))
            }
        }
        // Parou no meio da espera: sem esta linha o relatorio nao mostra que a
        // pessoa desistiu antes da proxima tentativa.
        if (!running) YooLog.add("INFO", "SES", "reconexao cancelada pelo app")
        return running
    }

    private fun teardown() {
        runCatching { request("TEARDOWN ${sessionUrl.ifEmpty { baseUrl }} RTSP/1.0", emptyList(), readResponse = false) }
        runCatching { socket?.close() }
        socket = null
        input = null
        output = null
        session = ""
        authHeader = null
        authChallenge = null
        authNc.set(0)
    }

    /** Uma sessao do inicio ao fim: TCP, SETUP, PLAY e o laco de stream. */
    private fun connectAndStream() {
        session = ""
        sdpSps = null
        sdpPps = null
        sdpVps = null
        sdpCodec = null
        sdpVideoPts = emptySet()
        sdpAudioPts = emptySet()
        sdpAudioRate = null
        keepAliveWithOptions = false
        sessionUrl = baseUrl
        Log.i(TAG, "conectando tcp $host:$port")
        connect()

        // 1) DESCRIBE numa conexao propria ANTES do SETUP para colher o SDP
        //    (sprop-parameter-sets). Cameras que nao mandam SPS/PPS in-band no
        //    RTP so decodificam com o CSD do SDP; antes o SETUP direto dava 200
        //    e o SDP nunca era lido (tela preta sem erro).
        var videoUrl: String? = null
        var audioUrl: String? = null
        var sdpFromDescribe = false
        runCatching {
            val (code, sdp) = describe()
            Log.i(TAG, "DESCRIBE -> $code")
            YooLog.add("INFO", "RTSP", "DESCRIBE -> $code")
            if (code == 200 && sdp.isNotBlank()) {
                val info = applySdp(sdp, baseUrl)
                videoUrl = info.videoUrl
                audioUrl = info.audioUrl
                sdpFromDescribe = videoUrl != null || info.sps != null
                Log.i(TAG, "SDP video=$videoUrl audio=$audioUrl")
                YooLog.add("INFO", "RTSP", "SDP video=$videoUrl audio=$audioUrl")
            }
        }.onFailure {
            Log.i(TAG, "DESCRIBE indisponivel: ${it.message}")
            YooLog.add("INFO", "RTSP", "DESCRIBE indisponivel: ${it.message}")
        }

        // 2) SETUP em conexao NOVA e SEM o Authorization aprendido no DESCRIBE:
        //    varios firmwares recusam/fecham o SETUP quando ele leva auth, e o
        //    dropSocket() tambem descarta o desafio Digest da conexao anterior.
        //    OPTIONS -> SETUP -> PLAY sem auth funciona nas HIipCamera/Yoosee;
        //    se o firmware exigir auth no SETUP, o request() refaz o 401 sozinho.
        dropSocket()
        connect()
        // Portas 10554/10555 sao O-KAM/VeePai/QC12: tenta o perfil av0_* direto
        // antes dos caminhos Yoosee/GW, sem esperar a varredura inteira.
        val okamFirst = if (port == 10554 || port == 10555) OKAM_PATHS.map { urlFor(it) } else emptyList()
        val directTargets = (okamFirst + listOf("$baseUrl/track1", baseUrl, urlFor("/media/video1"))).distinct()
        val setupTargets = (listOfNotNull(if (sdpFromDescribe) videoUrl else null) + directTargets).distinct()
        var (setupCode, setupResponse) = runSetup(setupTargets)

        // 3) Ultimo recurso: varios firmwares so aceitam SETUP (ou DESCRIBE)
        //    em um caminho especifico (/live/ch0, /videoMain, /11...) e
        //    respondem fechando a conexao nos outros. Como a camera derruba o
        //    socket, cada caminho ganha uma conexao nova (issues #19, #20, #22).
        if (setupCode != 200) {
            val ordered = if (port == 10554 || port == 10555) OKAM_PATHS + CANDIDATE_PATHS
            else CANDIDATE_PATHS + OKAM_PATHS
            val extraTargets = ordered
                .map { urlFor(it) }
                .filter { it != baseUrl && it != "$baseUrl/track1" && it != urlFor("/media/video1") }
                .distinct()
            YooLog.add("INFO", "RTSP", "procurando trilha em ${extraTargets.size} caminhos")
            val scan = scanTargets(extraTargets)
            setupCode = scan.code
            setupResponse = scan.response
            videoUrl = scan.video ?: videoUrl
            audioUrl = scan.audio ?: audioUrl
        }
        if (setupCode != 200) fail("SETUP", setupResponse)

        session = Regex("Session:\\s*([0-9a-zA-Z]+)").find(setupResponse)?.groupValues?.get(1).orEmpty()
        val videoTarget = lastVideoTarget

        // 4) Audio: trilha do SDP quando anunciada; sem SDP nenhum, chuta
        //    /track2 (a HIipCamera aceita: 200). Se o SETUP do audio FECHAR a
        //    conexao (firmware estrita), reconecta e refaz so o video: o G.711
        //    continua chegando multiplexado no canal do video.
        val audioTargets = when {
            audioUrl != null -> listOf(audioUrl)
            videoUrl == null -> listOf("${sessionUrl.ifEmpty { baseUrl }}/track2")
            else -> emptyList()
        }
        for (target in audioTargets) {
            val audioResp = runCatching {
                request(
                    "SETUP $target RTSP/1.0",
                    listOf("Transport: RTP/AVP/TCP;unicast;interleaved=2-3", "User-Agent: $UA")
                )
            }.getOrNull() ?: continue
            Log.i(TAG, "SETUP audio $target -> " + audioResp.replace("\r\n", " | "))
            if (statusCode(audioResp) == 200) {
                interleaved(audioResp)?.let { (rtp, _) -> audioChannel = rtp }
                Log.i(TAG, "trilha de audio separada (canal $audioChannel)")
                break
            }
            if (audioResp.isEmpty()) {
                Log.i(TAG, "SETUP audio fechou a conexao; refazendo so o video")
                reconnect("apos o audio fechar a conexao")
                runSetup(listOf(videoTarget)).let { (code, resp) ->
                    if (code != 200) fail("SETUP", resp)
                    session = Regex("Session:\\s*([0-9a-zA-Z]+)").find(resp)?.groupValues?.get(1).orEmpty()
                }
                break
            }
        }

        // A camera pode nao devolver resposta textual ao PLAY e comecar a mandar
        // frames na hora. Nao exigimos a resposta: o streamLoop trata os dois casos.
        request("PLAY $sessionUrl RTSP/1.0", listOf("User-Agent: $UA"), readResponse = false)

        // Cada tentativa e uma sessao nova: o probe recomeca a votacao.
        videoProbe = CodecProbe()
        pendingVideo.clear()
        codecLocked = false
        codecGuessed = false
        frameDecoded = false
        codecLockedAt = 0L
        firstPacketLogged = false
        firstAuLogged = false
        firstTs = -1L
        auCount = 0
        // Relogio do watchdog: conta a partir de agora, nao da sessao anterior.
        lastAuMs = System.currentTimeMillis()
        firstVideoPacketMs = 0L
        lastVideoPacketMs = 0L
        noAuWarned = false
        keepAliveOkLogged = false
        synchronized(writeLock) { ptzByCseq.clear() }
        listener.onConnected()
        YooLog.add("INFO", "RTSP", "conectado (SETUP OK, PLAY enviado)")
        streamLoop()
    }

    /** URL absoluta de um caminho na camera atual. */
    private fun urlFor(path: String): String =
        if (port == 554) "rtsp://$host$path" else "rtsp://$host:$port$path"

    /** Fecha e esquece o socket atual; a proxima tentativa abre outro. */
    private fun dropSocket() {
        runCatching { socket?.close() }
        socket = null
        input = null
        output = null
        session = ""
        // Auth e por conexao: o Authorization aprendido no DESCRIBE nao pode
        // vazar para o SETUP da conexao seguinte (varios firmwares recusam).
        authHeader = null
        authChallenge = null
        authNc.set(0)
    }

    private fun throwIfAuthError(t: Throwable) {
        // O aviso de senha precisa atravessar o runCatching do DESCRIBE.
        if (t is AuthRequired) throw t
    }

    /** Sinaliza que o firmware exige senha RTSP; a UI traduz a mensagem. */
    class AuthRequired : RuntimeException("RTSP password required")

    private fun connect() {
        val s = Socket()
        s.tcpNoDelay = true
        s.connect(InetSocketAddress(host, port), 5000)
        socket = s
        input = s.getInputStream()
        output = s.getOutputStream()
        s.soTimeout = 5000
    }

    private fun reconnect(reason: String) {
        Log.i(TAG, "reconectando ($reason)")
        runCatching { socket?.close() }
        session = ""
        connect()
    }

    /** Abre conexao nova se o socket anterior morreu (firmware fechou no SETUP). */
    private fun ensureConnected() {
        val s = socket
        if (s == null || s.isClosed) {
            session = ""
            connect()
        }
    }

    /**
     * Tenta SETUP em alvos x transportes; devolve (codigo, resposta bruta).
     * Quando a camera fecha a conexao sem responder, abre outra e continua no
     * proximo alvo - antes o plano B desistia no primeiro socket derrubado,
     * que e justamente o sintoma das issues #19/#22.
     */
    private fun runSetup(targets: List<String>): Pair<Int, String> {
        var code = -1
        var resp = ""
        var closed = 0
        var authSeen = false
        var authResponse = ""
        outer@ for (target in targets) {
            for (transport in transports) {
                ensureConnected()
                val r = try {
                    request(
                        "SETUP $target RTSP/1.0",
                        listOf("Transport: $transport", "User-Agent: $UA")
                    )
                } catch (e: Exception) {
                    closed++
                    Log.i(TAG, "SETUP $target: conexao caiu (${e.message})")
                    YooLog.add("WARN", "RTSP", "SETUP $target: camera fechou a conexao")
                    dropSocket()
                    continue@outer
                }
                Log.i(TAG, "SETUP $target -> " + r.replace("\r\n", " | "))
                resp = r
                code = statusCode(r)
                if (code == 200) {
                    interleaved(r)?.let { (rtp, _) -> videoChannel = rtp }
                    lastVideoTarget = target
                    sessionUrl = aggregateUrl(target)
                    break@outer
                }
                // 401/403: guarda o desafio e tenta outro caminho. Se nenhum
                // funcionar, o chamador decide entre "falta senha" e "senha
                // errada" - com senha o request() ja refez o SETUP.
                if (code == 401 || code == 403) {
                    authSeen = true
                    authResponse = r
                    // Depois do 401 o firmware costuma envenenar a conexao.
                    if (authHeader == null && authChallenge == null) dropSocket()
                    continue@outer
                }
                if (code == -1) {
                    // Resposta vazia = camera fechou o socket sem dizer nada.
                    closed++
                    YooLog.add("WARN", "RTSP", "SETUP $target: sem resposta, conexao fechada")
                    dropSocket()
                    break
                }
                if (code !in 400..499) fail("SETUP $target", r)
            }
        }
        if (closed > 0) {
            YooLog.add("WARN", "RTSP", "camera fechou a conexao em $closed tentativa(s) de SETUP")
        }
        if (authSeen) {
            if (password.isEmpty()) throw AuthRequired()
            fail("SETUP", authResponse)
        }
        return code to resp
    }

    private fun fail(stage: String, response: String) {
        val first = response.lineSequence().firstOrNull()?.trim().orEmpty()
        val hint = when {
            first.isEmpty() -> when {
                authHeader != null || authChallenge != null ->
                    " (the camera closed the connection; is the password correct?)"
                password.isEmpty() ->
                    " (the camera closed the connection without answering; if it has a password, fill in the password field)"
                else -> " (the camera closed the connection without answering)"
            }
            statusCode(response) == 401 || statusCode(response) == 403 ->
                if (authHeader != null || authChallenge != null) " (wrong password?)"
                else " (the camera requires a password over RTSP)"
            statusCode(response) == 404 -> " (this SETUP URI does not exist in the firmware)"
            statusCode(response) == 405 -> " (firmware does not accept SETUP on this URI)"
            statusCode(response) == 501 -> " (firmware does not implement SETUP)"
            statusCode(response) == 400 && (authHeader != null || authChallenge != null) ->
                " (wrong password?)"
            else -> ""
        }
        throw RuntimeException("$stage failed: $first$hint")
    }

    private fun statusCode(response: String): Int =
        Regex("RTSP/\\d\\.\\d (\\d{3})").find(response)
            ?.groupValues?.get(1)?.toIntOrNull() ?: -1

    private fun responseHeader(response: String, name: String): String? =
        Regex("(?im)^" + Regex.escape(name) + ":\\s*(.+)$").find(response)
            ?.groupValues?.get(1)?.trim()

    /** Par RTP/RTCP de canais intercalados devolvido no header Transport. */
    private fun interleaved(response: String): Pair<Int, Int>? {
        val transport = responseHeader(response, "Transport") ?: return null
        val m = Regex("interleaved=(\\d+)(?:-(\\d+))?").find(transport) ?: return null
        val rtp = m.groupValues[1].toIntOrNull() ?: return null
        val rtcp = m.groupValues[2].toIntOrNull() ?: (rtp + 1)
        return rtp to rtcp
    }

    private class ScanResult(
        val code: Int,
        val response: String,
        val video: String?,
        val audio: String?
    )

    /**
     * Varredura de caminhos no ultimo recurso: para cada URI faz DESCRIBE
     * (descobrir a trilha pelo SDP) e SETUP em conexao nova, porque o proprio
     * DESCRIBE envenena alguns firmwares. Antes so o SETUP era tentado e as
     * cameras que respondem 405 ao DESCRIBE da raiz ficavam de fora (#22).
     */
    private fun scanTargets(targets: List<String>): ScanResult {
        var lastCode = -1
        var lastResp = ""
        for (target in targets) {
            dropSocket()
            connect()
            var video: String? = null
            var audio: String? = null
            val described = runCatching { describe(target) }.getOrNull()
            if (described != null) {
                val (code, sdp) = described
                YooLog.add("INFO", "RTSP", "DESCRIBE $target -> $code")
                if (code == 200 && sdp.isNotBlank()) {
                    val info = applySdp(sdp, target)
                    video = info.videoUrl
                    audio = info.audioUrl
                    YooLog.add("INFO", "RTSP", "SDP $target: video=$video audio=$audio")
                } else if ((code == 401 || code == 403) && password.isEmpty()) {
                    throw AuthRequired()
                }
            }
            // SETUP em socket novo (o DESCRIBE pode ter fechado/envenenado).
            dropSocket()
            connect()
            val setupTargets = (listOfNotNull(video) + target).distinct()
            val (code, resp) = runSetup(setupTargets)
            lastCode = code
            lastResp = resp
            if (code == 200) return ScanResult(code, resp, video, audio)
        }
        return ScanResult(lastCode, lastResp, null, null)
    }

    /** DESCRIBE + corpo SDP (Content-Length), quando o firmware suportar. */
    private fun describe(url: String = baseUrl): Pair<Int, String> {
        val head = request(
            "DESCRIBE $url RTSP/1.0",
            listOf("Accept: application/sdp", "User-Agent: $UA")
        )
        val code = statusCode(head)
        if (code != 200) return code to ""
        val length = responseHeader(head, "Content-Length")?.toIntOrNull() ?: 0
        return code to readExactly(length)
    }

    private fun readExactly(n: Int): String {
        if (n <= 0) return ""
        val stream = input ?: return ""
        val buf = ByteArray(n)
        var read = 0
        while (read < n) {
            val r = stream.read(buf, read, n - read)
            if (r < 0) break
            read += r
        }
        return String(buf, 0, read, Charsets.US_ASCII)
    }

    /** Parseia o SDP e guarda codec/PT/CSD para o pipeline e o relatorio. */
    private fun applySdp(sdp: String, base: String): SdpInfo {
        val info = SdpParser.parse(sdp, base, host, port)
        sdpSps = null
        sdpPps = null
        sdpVps = null
        sdpCodec = null
        sdpVideoPts = emptySet()
        sdpAudioPts = emptySet()
        sdpAudioRate = null
        sdpSps = info.sps
        sdpPps = info.pps
        sdpVps = info.vps
        sdpVideoPts = info.videoPts
        sdpAudioPts = info.audioPts
        sdpAudioRate = info.audioRate
        info.audioRate?.let { listener.onAudioRate(it) }
        sdpCodec = when (info.videoCodec) {
            "AVC" -> CodecProbe.Codec.AVC
            "HEVC" -> CodecProbe.Codec.HEVC
            else -> null
        }
        val csd = when {
            info.sps != null && info.pps != null -> "SDP CSD presente"
            else -> "sem CSD no SDP"
        }
        YooLog.add(
            "INFO", "RTSP",
            "SDP: codec=${info.videoCodec ?: "?"} videoPt=${info.videoPts.ifEmpty { setOf(-1) }.joinToString(",")}" +
                " audioPt=${info.audioPts.joinToString(",")} $csd"
        )
        return info
    }

    /** Remove o sufixo da trilha para obter a URL agregada da sessao. */
    private fun aggregateUrl(target: String): String =
        target.replace(Regex("/trackID=\\d+$"), "").replace(Regex("/track\\d+$"), "")

    /**
     * Envia uma requisicao e (opcionalmente) espera a resposta de cabecalho.
     * Em 401 com desafio Digest (e senha configurada), calcula o Authorization
     * e reenvia a mesma requisicao uma vez.
     */
    private fun request(
        line: String,
        headers: List<String>,
        readResponse: Boolean = true,
        ptzTag: String? = null
    ): String {
        val first = send(line, headers, readResponse, ptzTag)
        if (!readResponse) return ""
        if (statusCode(first) == 401 && password.isNotEmpty()) {
            val challenge = responseHeader(first, "WWW-Authenticate")?.trim()
            if (challenge != null && challenge.startsWith("Digest", ignoreCase = true)) {
                buildDigestHeader(line, challenge)?.let {
                    Log.i(TAG, "401 Digest: reenviando com Authorization")
                    authChallenge = challenge
                    return send(line, headers)
                }
                Log.w(TAG, "desafio Digest nao suportado: $challenge")
            }
            // Firmwares antigos pedem Basic; responder ao desafio e barato e
            // evita o "fechou sem responder" de quem tem senha (issue #20).
            if (challenge != null && challenge.startsWith("Basic", ignoreCase = true)) {
                val token = android.util.Base64.encodeToString(
                    "$username:$password".toByteArray(Charsets.UTF_8),
                    android.util.Base64.NO_WRAP
                )
                Log.i(TAG, "401 Basic: reenviando com Authorization")
                YooLog.add("INFO", "RTSP", "autenticacao Basic")
                authHeader = "Basic $token"
                return send(line, headers)
            }
        }
        return first
    }

    private fun send(line: String, headers: List<String>, readResponse: Boolean = true, ptzTag: String? = null): String {
        synchronized(writeLock) {
            cseq += 1
            lastRequestCseq = cseq
            // Guarda o CSeq do PTZ para o streamLoop reconhecer a resposta.
            if (ptzTag != null && line.startsWith("SET_PARAMETER")) {
                ptzByCseq[cseq] = ptzTag
                while (ptzByCseq.size > 12) {
                    ptzByCseq.remove(ptzByCseq.keys.first())
                }
                // Issue #29: cada comando no log com o CSeq — a resposta casa
                // pelo CSeq, e o 200 OK so prova aceite, nao movimento fisico.
                YooLog.add("INFO", "PTZ", "enviado: $ptzTag (CSeq $cseq)")
            }
            if (line.startsWith("GET_PARAMETER") || line.startsWith("OPTIONS")) lastKeepAliveCseq = cseq
            val sb = StringBuilder()
            sb.append(line).append("\r\n")
            sb.append("CSeq: ").append(cseq).append("\r\n")
            if (session.isNotEmpty()) sb.append("Session: ").append(session).append("\r\n")
            // Digest e recalculado por request: o campo `uri` do header tem que
            // casar com a URL atual (SETUP, PLAY, OPTIONS...). Guardar o header
            // pronto fazia o PLAY sair com o uri do SETUP e levar 401 calado.
            (authHeader ?: authChallenge?.let { buildDigestHeader(line, it) })
                ?.let { sb.append("Authorization: ").append(it).append("\r\n") }
            headers.forEach { sb.append(it).append("\r\n") }
            sb.append("\r\n")
            output?.write(sb.toString().toByteArray(Charsets.US_ASCII))
            output?.flush()
        }
        // Sem leitura aqui com readResponse=false: a HIipCamera responde cru e
        // as vezes ja comecou a mandar video - readHeader comeria frames como
        // texto e dessincronizaria o parser (imagem verde, lixo no log).
        return if (readResponse) readHeader() else ""
    }

    /** Monta o header Authorization: Digest para o metodo/URI da requisicao. */
    private fun buildDigestHeader(requestLine: String, challenge: String): String? {
        // (?:^|[,\s]) antes da chave: "nonce" nao pode casar dentro de "cnonce".
        fun value(key: String): String? {
            val m = Regex("(?i)(?:^|[,\\s])$key\\s*=\\s*(\"([^\"]*)\"|([^,\\s]+))").find(challenge)
                ?: return null
            return m.groupValues[2].ifEmpty { m.groupValues[3] }
        }
        val algorithm = value("algorithm") ?: "MD5"
        if (!algorithm.equals("MD5", true)) return null // MD5-sess: fora do escopo
        val realm = value("realm") ?: return null
        val nonce = value("nonce") ?: return null
        val qop = value("qop")
            ?.split(',')?.map { it.trim() }
            ?.firstOrNull { it.equals("auth", true) } ?: ""
        val opaque = value("opaque")
        val method = requestLine.substringBefore(' ').uppercase()
        val uri = requestLine.split(' ').getOrNull(1) ?: return null

        val ha1 = md5("$username:$realm:$password")
        val ha2 = md5("$method:$uri")
        val nc = String.format("%08x", authNc.incrementAndGet())
        val response = if (qop.isEmpty()) md5("$ha1:$nonce:$ha2")
        else md5("$ha1:$nonce:$nc:$cnonce:$qop:$ha2")

        val sb = StringBuilder("Digest ")
            .append("username=\"").append(username).append("\", ")
            .append("realm=\"").append(realm).append("\", ")
            .append("nonce=\"").append(nonce).append("\", ")
            .append("uri=\"").append(uri).append("\", ")
            .append("response=\"").append(response).append("\", ")
            .append("algorithm=MD5")
        if (qop.isNotEmpty()) {
            sb.append(", qop=auth, nc=").append(nc).append(", cnonce=\"").append(cnonce).append("\"")
        }
        if (opaque != null) sb.append(", opaque=\"").append(opaque).append("\"")
        return sb.toString()
    }

    private fun md5(s: String): String =
        MessageDigest.getInstance("MD5").digest(s.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }

    private fun readHeader(): String {
        val stream = input ?: return ""
        val sb = StringBuilder()
        while (running || sb.isEmpty()) {
            val b = stream.read()
            if (b < 0) break
            sb.append(b.toChar())
            if (sb.endsWith("\r\n\r\n")) break
            if (sb.length > 16_384) break
        }
        return sb.toString()
    }

    private fun streamLoop() {
        val s = socket ?: return
        s.soTimeout = 1000
        val stream = input ?: return
        val chunk = ByteArray(65_536)
        var pending = ByteArray(0)
        var lastKeepAlive = System.currentTimeMillis()
        lastAuMs = lastKeepAlive

        while (running) {
            // Keepalive por TEMPO, nao so no timeout de leitura: com video
            // fluindo o read nunca estoura, e sem cliente->servidor o servidor
            // corta a sessao (60s no gortsplib). Nas HIipCamera o stream de
            // video para em ~15-20s sem ping, entao 20s era tarde.
            if (System.currentTimeMillis() - lastKeepAlive > KEEP_ALIVE_MS) {
                sendKeepAlive()
                lastKeepAlive = System.currentTimeMillis()
            }
            // Video comecou e parou de chegar com o TCP vivo: tela congela no
            // ultimo quadro sem nenhum outro sintoma. Reconecta em vez de ficar
            // eternamente no ultimo frame (issues #4/#17).
            if (auCount > 0 && System.currentTimeMillis() - lastAuMs > STALL_TIMEOUT_MS) {
                val secs = (System.currentTimeMillis() - lastAuMs) / 1000
                YooLog.add("WARN", "RTSP", "sem video ha ${secs}s; refazendo a sessao")
                throw RuntimeException("stream stalled (${secs}s without video)")
            }
            // Pacotes de video fluindo e NENHUM access unit fechado em 10s: o
            // stream nunca chega ao decoder e a tela fica preta sem erro algum
            // (issue #28). Sem este aviso o relatorio nao diz nada entre o
            // "1o pacote de video" e o fim da sessao.
            if (!noAuWarned && firstVideoPacketMs > 0 && auCount == 0 &&
                System.currentTimeMillis() - firstVideoPacketMs > NO_AU_TIMEOUT_MS
            ) {
                noAuWarned = true
                YooLog.add(
                    "WARN", "RTSP",
                    "video chega ha ${NO_AU_TIMEOUT_MS / 1000}s sem fechar nenhum access unit"
                )
            }
            // Palpite de codec (sem SDP/probe) e nenhum quadro ate agora:
            // troca para o outro codec no mesmo socket e espera o proximo IDR.
            if (codecLocked && codecGuessed && !frameDecoded && auCount > 0 &&
                codecLockedAt > 0 && System.currentTimeMillis() - codecLockedAt > GUESS_TIMEOUT_MS
            ) {
                val next = if (codecIsAvc) CodecProbe.Codec.HEVC else CodecProbe.Codec.AVC
                val nextName = if (codecIsAvc) "HEVC" else "AVC"
                YooLog.add("WARN", "RTSP", "palpite de codec revertido para $nextName (sem quadro)")
                lockCodec(next, guessed = false, source = "reversao")
            }
            val n = try {
                stream.read(chunk)
            } catch (_: SocketTimeoutException) {
                continue
            }
            if (n < 0) break
            if (n == 0) continue
            val data = if (pending.isEmpty()) chunk.copyOf(n) else pending + chunk.copyOf(n)
            var off = 0
            while (off + 4 <= data.size) {
                if (data[off] == 0x24.toByte()) {
                    val channel = data[off + 1].toInt() and 0xFF
                    val len = ((data[off + 2].toInt() and 0xFF) shl 8) or (data[off + 3].toInt() and 0xFF)
                    if (off + 4 + len > data.size) break // frame incompleto
                    // canais negociados no SETUP (video e audio, quando separado)
                    if (channel == videoChannel || channel == audioChannel) {
                        handleRtp(data, off + 4, len, channel)
                    }
                    off += 4 + len
                } else {
                    // resposta RTSP textual (ex.: do PLAY), pula ate o fim do cabecalho
                    val end = indexOfHeaderEnd(data, off)
                    if (end < 0) break
                    val text = String(data, off, end - off, Charsets.US_ASCII)
                    val firstLine = text.lineSequence().firstOrNull().orEmpty()
                    // Resposta cru misturada com video sai binaria: nao despeja
                    // lixo no logcat (so a primeira linha + tamanho).
                    val imprimivel = text.none { it < ' ' && it != '\r' && it != '\n' && it != '\t' }
                    if (imprimivel) {
                        Log.i(TAG, "resp -> " + text.replace("\r\n", " | "))
                    } else {
                        Log.i(TAG, "resp binaria (${end - off}B) ate CSeq: " +
                            Regex("CSeq:\\s*(\\d+)").find(text)?.groupValues?.get(1))
                    }
                    val code = Regex("RTSP/\\d\\.\\d (\\d{3})").find(firstLine)
                        ?.groupValues?.get(1)?.toIntOrNull()
                    val respCseq = Regex("CSeq:\\s*(\\d+)", RegexOption.IGNORE_CASE).find(text)
                        ?.groupValues?.get(1)?.toIntOrNull()
                    val ptzCommand = synchronized(writeLock) {
                        respCseq?.let { ptzByCseq.remove(it) }
                    }
                    if (code != null && ptzCommand != null) {
                        // Resposta de um SET_PARAMETER de PTZ: informa sem derrubar
                        // o stream. O CSeq casa 1:1 com o comando enviado (issue #29).
                        YooLog.add("INFO", "PTZ", "resposta $code para $ptzCommand (CSeq $respCseq)")
                        listener.onPtzResult(code, ptzCommand)
                    } else if (code != null && respCseq == lastKeepAliveCseq) {
                        // Resposta do keepalive — o "CSeq sem comando" que
                        // aparecia no relatorio sem explicacao (issue #29).
                        if (code >= 400) {
                            // Sessao expirada/recusada: reconectar JÁ em vez de
                            // esperar o socket morrer (que pode levar 1 minuto).
                            if (code == 454 || code == 401 || code == 403) {
                                YooLog.add("WARN", "RTSP", "keepalive recusado ($code); refazendo a sessao")
                                throw RuntimeException("keepalive rejected: $code")
                            }
                            if (code == 405) {
                                keepAliveWithOptions = true
                                YooLog.add("INFO", "RTSP", "keepalive por OPTIONS")
                            }
                            Log.w(TAG, "keepalive respondeu $code; seguindo")
                        } else if (!keepAliveOkLogged) {
                            keepAliveOkLogged = true
                            YooLog.add("INFO", "RTSP", "keepalive OK (CSeq $respCseq)")
                        }
                    } else if (code != null && code >= 400) {
                        YooLog.add("ERROR", "RTSP", "camera respondeu: $firstLine")
                        throw RuntimeException("camera replied: $firstLine")
                    }
                    off = end
                }
            }
            pending = if (off >= data.size) ByteArray(0) else data.copyOfRange(off, data.size)
        }
    }

    private fun handleRtp(data: ByteArray, off: Int, len: Int, channel: Int) {
        if (len < 12) return
        val b0 = data[off].toInt() and 0xFF
        if ((b0 ushr 6) != 2) return // versao RTP
        val csrc = b0 and 0x0F
        val hasExt = (b0 and 0x10) != 0
        val b1 = data[off + 1].toInt() and 0xFF
        val marker = (b1 and 0x80) != 0
        val payloadType = b1 and 0x7F

        val ts = ((data[off + 4].toLong() and 0xFF) shl 24) or
                 ((data[off + 5].toLong() and 0xFF) shl 16) or
                 ((data[off + 6].toLong() and 0xFF) shl 8) or
                 (data[off + 7].toLong() and 0xFF)

        var headerLen = 12 + 4 * csrc
        if (hasExt) {
            if (len < headerLen + 4) return
            val extWords = ((data[off + headerLen + 2].toInt() and 0xFF) shl 8) or
                           (data[off + headerLen + 3].toInt() and 0xFF)
            headerLen += 4 + 4 * extWords
        }
        if (headerLen >= len) return

        val payloadLen = len - headerLen
        val payload = data.copyOfRange(off + headerLen, off + len)

        // Audio: canal proprio (negociado no SETUP) ou G.711 multiplexado no
        // canal de video. PTs dinamicos do SDP tambem sao roteados para audio;
        // antes iam parar no depacketizer de video e podiam travar a imagem.
        val pm = if (payloadType == PT_PCMU || payloadType == PT_PCMA || payloadType in sdpAudioPts)
            payloadType else -1
        if (channel == audioChannel && channel != videoChannel) {
            if (pm >= 0) listener.onAudio(payload, payloadType, ts)
            return
        }
        if (pm >= 0) {
            listener.onAudio(payload, payloadType, ts)
            return
        }
        if (payloadLen <= 0) return

        // Se o SDP anunciou os PTs de video, descarta qualquer outro PT (ex.:
        // audio dinamico no mesmo canal) em vez de alimentar o decoder.
        if (sdpVideoPts.isNotEmpty() && payloadType !in sdpVideoPts) return

        val now = System.currentTimeMillis()
        lastVideoPacketMs = now
        if (firstVideoPacketMs == 0L) firstVideoPacketMs = now
        if (!firstPacketLogged) {
            firstPacketLogged = true
            YooLog.add(
                "INFO", "RTSP",
                "1o pacote de video: ch=$channel pt=$payloadType ${payloadLen}B"
            )
        }

        // Ainda nao sabemos se a camera manda H.265 ou H.264: os primeiros
        // pacotes (SPS/PPS/IDR) ficam guardados e sao remontados em ordem
        // assim que o codec e decidido (SDP tem prioridade sobre o probe).
        if (!codecLocked) {
            val fromSdp = sdpCodec
            if (fromSdp != null) {
                lockCodec(fromSdp, guessed = false, source = "SDP")
            } else {
                val verdict = videoProbe.observe(payload[0].toInt(), payloadLen)
                if (verdict != null) {
                    lockCodec(verdict, guessed = false, source = "probe")
                } else if (pendingVideo.size >= MAX_PENDING_VIDEO) {
                    // Stream sem cabecalho reconhecivel: mantem o comportamento
                    // antigo (HEVC), mas marca como palpite para reverter se o
                    // decoder nao produzir quadro (issue #43/#30).
                    lockCodec(CodecProbe.Codec.HEVC, guessed = true, source = "palpite")
                } else {
                    pendingVideo.add(Triple(payload, marker, ts))
                    return
                }
            }
        }

        emit(depacketizer.onRtpPayload(payload, payloadLen, marker, ts))
    }

    /** Fecha o veredito do codec e remonta o que chegou antes dele. */
    private fun lockCodec(
        codec: CodecProbe.Codec,
        guessed: Boolean = false,
        source: String = "probe",
    ) {
        val initial = !codecLocked
        codecLocked = true
        codecGuessed = guessed
        codecLockedAt = System.currentTimeMillis()
        val avc = codec == CodecProbe.Codec.AVC
        codecIsAvc = avc
        depacketizer = if (avc) AvcDepacketizer() else HevcDepacketizer()
        YooLog.add(
            "INFO", "RTSP",
            (if (avc) "codec do video: AVC (H.264)" else "codec do video: HEVC (H.265)") +
                " [$source${if (guessed) ", palpite" else ""}]"
        )
        val sps = sdpSps
        val pps = sdpPps
        val vps = if (avc) null else sdpVps
        listener.onVideoCodec(avc, sps, pps, vps, guessed, source)
        if (initial) {
            val pending = pendingVideo.toList()
            pendingVideo.clear()
            for ((p, m, t) in pending) emit(depacketizer.onRtpPayload(p, p.size, m, t))
        } else {
            // Reversao de palpite: descarta o que estava no depacketizer antigo.
            pendingVideo.clear()
            firstTs = -1L
        }
    }

    private fun emit(unit: AccessUnit?) {
        if (unit == null) return
        if (!firstAuLogged) {
            firstAuLogged = true
            val msg = "1o access unit: ${unit.nals.size} NALs"
            Log.i(TAG, msg)
            YooLog.add("INFO", "RTSP", msg)
        }
        auCount++
        lastAuMs = System.currentTimeMillis()

        if (firstTs < 0) firstTs = unit.rtpTimestamp
        var delta = unit.rtpTimestamp - firstTs
        if (delta < 0) delta += 0x1_0000_0000L
        val ptsUs = delta * 1_000_000L / RTP_CLOCK
        listener.onAccessUnit(unit.nals, ptsUs)
    }

    private fun indexOfHeaderEnd(data: ByteArray, from: Int): Int {
        var i = from
        while (i + 4 <= data.size) {
            if (data[i] == 0x0D.toByte() && data[i + 1] == 0x0A.toByte() &&
                data[i + 2] == 0x0D.toByte() && data[i + 3] == 0x0A.toByte()
            ) return i + 4
            i++
        }
        return -1
    }

    private fun sendKeepAlive() {
        val url = sessionUrl.ifEmpty { baseUrl }
        val line = if (keepAliveWithOptions) "OPTIONS $url RTSP/1.0"
        else "GET_PARAMETER $url RTSP/1.0"
        runCatching { request(line, emptyList(), readResponse = false) }
    }

    /**
     * PTZ pela MESMA sessao do stream (a camera aceita poucas sessoes
     * simultaneas). A resposta chega pelo streamLoop e e reportada em
     * onPtzResult, com o CSeq casado com o comando (issue #29).
     *
     * Um unico worker em fila (antes: uma thread por comando — segurar o
     * botao criaria dezenas delas).
     */
    fun sendPtz(command: String) {
        if (!running) {
            listener.onError("PTZ $command: not connected", null)
            return
        }
        if (!ptzQueue.offer(command)) {
            // Segurar o botao repete o comando a cada 400ms: descarta o mais
            // antigo em vez de derrubar a fila (a camera so precisa do ultimo).
            ptzQueue.poll()
            ptzQueue.offer(command)
        }
    }

    private fun ptzLoop() {
        try {
            while (running) {
                val command = try {
                    ptzQueue.take()
                } catch (_: InterruptedException) {
                    break
                }
                runCatching {
                    request(
                        "SET_PARAMETER ${sessionUrl.ifEmpty { baseUrl }} RTSP/1.0",
                        listOf("Content-type: ptzCmd: $command"),
                        readResponse = false,
                        ptzTag = command
                    )
                    Log.i(TAG, "PTZ enviado: $command")
                }.onFailure {
                    // Socket morto (reconexao em andamento, por exemplo): WARN no
                    // relatorio; a resposta da camera, quando chega, e o
                    // onPtzResult que conta.
                    YooLog.add("WARN", "PTZ", "falha ao enviar $command: ${it.message}")
                }
            }
        } finally {
            ptzQueue.clear()
        }
    }
}
