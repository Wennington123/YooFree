package br.yoofree.app.media

import android.media.MediaCodec
import android.media.MediaFormat
import android.util.Log
import android.view.Surface
import br.yoofree.app.diag.YooLog
import java.nio.ByteBuffer
import java.util.ArrayDeque

/**
 * Decodifica HEVC ou H.264 e joga no Surface (TextureView).
 *
 * O codec vem do RtspClient (CodecProbe) antes do primeiro access unit: as
 * cameras dessa linha mandam um dos dois, e o decoder precisa do MIME e do CSD
 * certos (HEVC: VPS+SPS+PPS; AVC: SPS+PPS).
 *
 * REGRA DE OURO: o MediaCodec e tocado SO pela thread `hevc-decoder`.
 *
 * Antes, setSurface()/feed() chamavam o codec segurando o lock, que a thread de
 * decode mantinha durante dequeueInputBuffer(10_000):
 *  - a main (listener da TextureView) ficava presa ate 10s -> ANR;
 *  - release() de fora da thread de decode -> "Pending dequeue input buffer
 *    request cancelled" e "Invalid to call at Released state" (issues #4/#17).
 * Agora setSurface()/feed() so publicam estado e acordam a thread; quem cria,
 * usa e libera o codec e sempre ela.
 */
class VideoDecoder(
    private val onError: (String) -> Unit
) {
    /** Dispara no primeiro quadro REALMENTE decodificado (nao no 1o pacote). */
    var onFirstFrame: (() -> Unit)? = null

    /** Dimensoes reais do quadro (formato de saida do decoder, ja com crop). */
    var onVideoSize: ((Int, Int) -> Unit)? = null

    private val lock = Object()
    private val queue = ArrayDeque<Pair<ByteArray, Long>>()

    // Estado do codec: escrito apenas pela thread de decode, lido com lock.
    @Volatile private var codec: MediaCodec? = null
    private var surface: Surface? = null
    private var reconfigure = false
    /** true = H.264/AVC; false = HEVC. Definido pelo RtspClient antes do 1o AU. */
    @Volatile private var avc = false
    private var vps: ByteArray? = null
    private var sps: ByteArray? = null
    private var pps: ByteArray? = null
    @Volatile private var running = false
    private var firstFrame = true

    // So renderiza depois do primeiro IDR: decodificar P-frame sem referencia
    // gera imagem "quebrada" (artefatos de predict sem base).
    private var waitingKeyframe = true
    private var waitingSince = 0L
    private var lastOverflowLog = 0L

    // Estrategia do decodificador. Cada falha SEM nenhum quadro produzido
    // avanca uma tentativa (outro empacotamento de CSD, depois decoder de
    // software). Zera no primeiro frame decodificado.
    @Volatile private var decoderAttempt = 0
    @Volatile private var consecutiveFailures = 0
    @Volatile private var fatalDecoderError = false
    /** Inicio da espera pelo primeiro quadro desta sessao/surface. */
    private var frameWaitStart = 0L
    private var fedSinceConfig = false

    /** Volta a estrategia inicial (novo surface/sessao). Chamado com o lock. */
    private fun resetDecoderStrategy() {
        decoderAttempt = 0
        consecutiveFailures = 0
        fatalDecoderError = false
    }

    private val startCode = byteArrayOf(0, 0, 0, 1)

    fun start() {
        if (running) return
        running = true
        synchronized(lock) {
            waitingKeyframe = true
            waitingSince = System.currentTimeMillis()
            frameWaitStart = waitingSince
            resetDecoderStrategy()
        }
        Thread(::decodeLoop, "hevc-decoder").apply { isDaemon = true }.start()
    }

    fun stop() {
        running = false
        synchronized(lock) {
            queue.clear()
            lock.notifyAll()
        }
        // O codec NAO e liberado aqui: quem libera e a thread de decode ao sair.
    }

    /** Publica a surface nova; a thread de decode troca o codec sozinha. */
    fun setSurface(newSurface: Surface?) {
        synchronized(lock) {
            if (surface === newSurface) return
            surface = newSurface
            reconfigure = true
            if (newSurface != null) resetDecoderStrategy()
            YooLog.add("INFO", "DEC", if (newSurface != null) "surface anexada" else "surface removida")
            firstFrame = true
            waitingKeyframe = true
            waitingSince = System.currentTimeMillis()
            frameWaitStart = waitingSince
            lock.notifyAll()
        }
    }

    /**
     * Sessao RTSP nova (reconexao): descarta o que sobrou e espera um IDR novo.
     * O que ja esta na tela fica la ate o proximo quadro — nao pisca preto.
     */
    fun restartStream() {
        synchronized(lock) {
            queue.clear()
            waitingKeyframe = true
            waitingSince = System.currentTimeMillis()
            if (firstFrame) frameWaitStart = waitingSince
            // Sessao nova: da outra chance ao video mesmo depois de desistir
            // (o stream pode ter mudado de perfil/resolucao).
            if (fatalDecoderError) resetDecoderStrategy()
        }
    }

    /**
     * Codec decidido pelo RtspClient (CodecProbe). Chamado antes de alimentar
     * o primeiro access unit; se mudar no meio da sessao, o codec e refeito.
     */
    fun setCodec(isAvc: Boolean) {
        synchronized(lock) {
            if (avc == isAvc) return
            avc = isAvc
            vps = null
            sps = null
            pps = null
            reconfigure = true
            waitingKeyframe = true
            waitingSince = System.currentTimeMillis()
            if (firstFrame) frameWaitStart = waitingSince
            YooLog.add("INFO", "DEC", if (isAvc) "codec AVC (H.264)" else "codec HEVC (H.265)")
            lock.notifyAll()
        }
    }

    /** CSD vindo do SDP (sprop-parameter-sets), antes de qualquer access unit. */
    fun setCsd(sps: ByteArray, pps: ByteArray, vps: ByteArray?) {
        synchronized(lock) {
            this.sps = sps
            this.pps = pps
            this.vps = vps
            reconfigure = true
            waitingKeyframe = true
            waitingSince = System.currentTimeMillis()
            lock.notifyAll()
        }
    }

    fun feed(nals: List<ByteArray>, ptsUs: Long) {
        // Decoder sem recuperacao possivel: nao acumula fila nem tenta de novo.
        if (fatalDecoderError) return
        synchronized(lock) {
            var newCsd = false
            var keyframe = false
            for (nal in nals) {
                if (nal.size < 2) continue
                if (avc) {
                    when (nal[0].toInt() and 0x1F) {
                        7 -> {
                            val cur = sps
                            if (cur == null) {
                                sps = Csd.normalized(nal)
                                newCsd = true
                            } else if (!Csd.avcSpsEquivalent(cur, nal)) {
                                sps = Csd.normalized(nal)
                                newCsd = true
                            }
                            // SPS equivalente ao em uso: ignora (reenvio in-band a cada IDR)
                        }
                        8 -> {
                            val cur = pps
                            if (cur == null) {
                                pps = Csd.normalized(nal)
                                newCsd = true
                            } else if (!Csd.nalEquivalent(cur, nal)) {
                                // PPS novo sozinho: guarda para a proxima configuracao,
                                // mas nao reinicia o decoder (CSD in-band varia a cada GOP)
                                pps = Csd.normalized(nal)
                            }
                        }
                        5 -> keyframe = true // IDR
                    }
                } else {
                    when ((nal[0].toInt() ushr 1) and 0x3F) {
                        32 -> {
                            val cur = vps
                            if (cur == null || !Csd.nalEquivalent(cur, nal)) {
                                vps = Csd.normalized(nal)
                                newCsd = true
                            }
                        }
                        33 -> {
                            val cur = sps
                            if (cur == null || !Csd.nalEquivalent(cur, nal)) {
                                sps = Csd.normalized(nal)
                                newCsd = true
                            }
                        }
                        34 -> {
                            val cur = pps
                            if (cur == null) {
                                pps = Csd.normalized(nal)
                                newCsd = true
                            } else if (!Csd.nalEquivalent(cur, nal)) {
                                pps = Csd.normalized(nal)
                            }
                        }
                        19, 20, 21 -> keyframe = true // IDR_W_RADL / IDR_N_LP / CRA
                    }
                }
            }
            val csdOk = if (avc) sps != null && pps != null else vps != null && sps != null && pps != null
            // CSD realmente novo no meio do stream (mudou resolucao/perfil ou
            // camera reiniciou): a thread de decode descarta o codec e reconfigura.
            if (newCsd && csdOk) {
                reconfigure = true
                waitingKeyframe = true
                waitingSince = System.currentTimeMillis()
            }
            if (!csdOk) return
            if (surface == null) return
            if (waitingKeyframe) {
                val waited = System.currentTimeMillis() - waitingSince
                if (!keyframe && waited < KEYFRAME_TIMEOUT_MS) return
                if (!keyframe) {
                    Log.w(TAG, "sem IDR em ${waited}ms; aceitando frames sem referencia")
                    YooLog.add("WARN", "DEC", "sem IDR em ${waited}ms; aceitando P-frames sem referencia")
                }
                waitingKeyframe = false
                queue.clear()
            } else if (keyframe) {
                queue.clear() // IDR novo: joga fora fila atrasada
            }
            // Backpressure: fila quase cheia -> descarta NALs novos SEM zerar a
            // fila nem exigir IDR. Preserva a continuidade do decode.
            if (queue.size >= MAX_QUEUE) {
                if (System.currentTimeMillis() - lastOverflowLog > 5_000L) {
                    Log.w(TAG, "fila cheia (${queue.size}); descartando quadros ate drenar")
                    YooLog.add("WARN", "DEC", "fila cheia (${queue.size}); descartando quadros")
                    lastOverflowLog = System.currentTimeMillis()
                }
                return
            }
            queue.addLast(buildAnnexB(nals) to ptsUs)
            lock.notifyAll()
        }
    }

    private fun buildAnnexB(nals: List<ByteArray>): ByteArray {
        var size = 0
        for (nal in nals) size += startCode.size + nal.size
        val out = ByteArray(size)
        var pos = 0
        for (nal in nals) {
            System.arraycopy(startCode, 0, out, pos, startCode.size); pos += startCode.size
            System.arraycopy(nal, 0, out, pos, nal.size); pos += nal.size
        }
        return out
    }

    private fun decodeLoop() {
        val info = MediaCodec.BufferInfo()
        try {
            while (running) {
                // 1) Reconfiguracao pendente (surface nova / CSD novo / troca de
                //    codec apos erro): so esta thread cria e libera MediaCodec.
                var doConfig = false
                var cfgSurface: Surface? = null
                synchronized(lock) {
                    if (!running) return
                    if (reconfigure) {
                        reconfigure = false
                        cfgSurface = surface
                        doConfig = true
                    }
                }
                if (doConfig) {
                    releaseCodec()
                    if (cfgSurface != null) configure(cfgSurface!!)
                    continue
                }

                val c = codec
                if (c == null) {
                    synchronized(lock) { lock.wait(50) }
                    continue
                }

                // Codec aceitou buffers e nunca devolveu um quadro (HEVC 10-bit
                // em decoder 8-bit, por exemplo): sem isso a tela fica preta
                // para sempre com o status "Conectado" (issue #27).
                if (firstFrame && fedSinceConfig && frameWaitStart > 0 &&
                    System.currentTimeMillis() - frameWaitStart > NO_OUTPUT_TIMEOUT_MS
                ) {
                    codecFailed(
                        IllegalStateException("nenhum quadro decodificado em ${NO_OUTPUT_TIMEOUT_MS}ms"),
                        "no-output"
                    )
                    continue
                }

                // Drena a saida antes de alimentar: evita acumulo de quadros
                // prontos no codec enquanto a fila de entrada esvazia.
                if (!drainOutputs(c, info)) continue

                val hasWork = synchronized(lock) { queue.isNotEmpty() }
                if (!hasWork) {
                    synchronized(lock) { lock.wait(8) }
                    continue
                }

                // FORA do lock: este dequeue pode esperar ate 10ms, nunca 10s.
                val inIndex = try {
                    c.dequeueInputBuffer(10_000)
                } catch (e: Exception) {
                    codecFailed(e, "dequeueInput")
                    continue
                }
                if (inIndex < 0) continue

                val item = synchronized(lock) { queue.pollFirst() }
                if (item == null) {
                    runCatching { c.queueInputBuffer(inIndex, 0, 0, 0, 0) }
                    continue
                }
                val input = runCatching { c.getInputBuffer(inIndex) }.getOrNull()
                if (input == null) {
                    runCatching { c.queueInputBuffer(inIndex, 0, 0, 0, 0) }
                    continue
                }
                try {
                    input.clear()
                    if (item.first.size > input.capacity()) {
                        // AU maior que o buffer de entrada (nal lixo pos-desync):
                        // descarta em vez de estourar o put e matar o decoder.
                        Log.w(TAG, "AU ${item.first.size}B > buffer ${input.capacity()}B; descartando")
                        YooLog.add("WARN", "DEC", "AU grande demais (${item.first.size}B); descartado")
                        c.queueInputBuffer(inIndex, 0, 0, 0, 0)
                    } else {
                        input.put(item.first)
                        c.queueInputBuffer(inIndex, 0, item.first.size, item.second, 0)
                        fedSinceConfig = true
                    }
                } catch (e: Exception) {
                    codecFailed(e, "queueInput")
                    continue
                }
                drainOutputs(c, info)
            }
        } finally {
            releaseCodec()
            Log.i(TAG, "thread de decode encerrada")
        }
    }

    /** Codec morreu: descarta e espera o proximo CSD reconfigurar do zero. */
    private fun codecFailed(e: Exception, where: String) {
        // Codec que se liberou sozinho (erro interno) responde "Invalid to call
        // at Released state" em toda chamada seguinte. Sem este reset a thread
        // ficava num laco de excecao e a tela congelava no ultimo quadro.
        Log.e(TAG, "decoder falhou em $where, liberando para reconfigurar", e)
        val detail = if (e is MediaCodec.CodecException) {
            " [codec=0x${Integer.toHexString(e.errorCode)} diag=${e.diagnosticInfo}]"
        } else ""
        YooLog.add("ERROR", "DEC", "decoder: ${e.javaClass.simpleName}: ${e.message}$detail")
        consecutiveFailures++
        if (consecutiveFailures >= MAX_CONSECUTIVE_FAILURES) {
            giveUpOnVideo()
            return
        }
        // Proxima tentativa usa outra variante de CSD/decoder. "no-output" e
        // diferente: o decoder ACEITOU os buffers e nunca devolveu quadro —
        // reempacotar o CSD no mesmo decoder nao muda nada (perfil 10-bit que
        // o hardware nao decodifica). Pula direto pro software: antes eram
        // 2-3 watchdogs de 8s ate chegar nele (13s ate o 1o quadro, issue #29).
        decoderAttempt = if (where == "no-output") LAST_ATTEMPT
        else minOf(decoderAttempt + 1, LAST_ATTEMPT)
        synchronized(lock) {
            waitingKeyframe = true
            waitingSince = System.currentTimeMillis()
            frameWaitStart = waitingSince
            reconfigure = true
        }
        releaseCodec()
    }

    private fun configure(surf: Surface) {
        val isAvc = avc
        val csdParts = synchronized(lock) {
            if (isAvc) {
                val s = sps
                val p = pps
                if (s == null || p == null) null else Triple(null, s, p)
            } else {
                val v = vps
                val s = sps
                val p = pps
                if (v == null || s == null || p == null) null else Triple(v, s, p)
            }
        } ?: return
        val attempt = decoderAttempt
        // Variantes de CSD: o MediaCodec da MediaTek (c2.mtk.hevc.decoder) e
        // outros fabricantes divergem no empacotamento. A 1a tentativa e a que
        // sempre funcionou; as seguintes cobrem os firmwares problematicos.
        val separateCsd = attempt == 1 || attempt == 2 || attempt == 3
        val noStartCode = attempt == 2
        val useSoftware = attempt >= 3
        var c: MediaCodec? = null
        try {
            val mime = if (isAvc) MediaFormat.MIMETYPE_VIDEO_AVC else MediaFormat.MIMETYPE_VIDEO_HEVC
            c = createCodec(mime, useSoftware)
            val format = MediaFormat.createVideoFormat(mime, WIDTH, HEIGHT)
            val sc = !noStartCode
            if (isAvc) {
                // AVC: csd-0 = SPS, csd-1 = PPS.
                format.setByteBuffer("csd-0", ByteBuffer.wrap(nalBytes(csdParts.second, sc)))
                format.setByteBuffer("csd-1", ByteBuffer.wrap(nalBytes(csdParts.third, sc)))
            } else if (separateCsd) {
                // HEVC: csd-0 = VPS, csd-1 = SPS, csd-2 = PPS (formato do doc).
                format.setByteBuffer("csd-0", ByteBuffer.wrap(nalBytes(csdParts.first!!, sc)))
                format.setByteBuffer("csd-1", ByteBuffer.wrap(nalBytes(csdParts.second, sc)))
                format.setByteBuffer("csd-2", ByteBuffer.wrap(nalBytes(csdParts.third, sc)))
            } else {
                // HEVC: VPS+SPS+PPS concatenados em csd-0 (formato antigo).
                val csd = nalBytes(csdParts.first!!, sc) +
                    nalBytes(csdParts.second, sc) + nalBytes(csdParts.third, sc)
                format.setByteBuffer("csd-0", ByteBuffer.wrap(csd))
            }
            c.configure(format, surf, null, 0)
            c.start()
            codec = c
            firstFrame = true
            fedSinceConfig = false
            YooLog.add(
                "INFO", "DEC",
                "codec ${if (isAvc) "AVC" else "HEVC"} ${c.name}" +
                    " (tentativa $attempt${if (useSoftware) ", software" else ""})"
            )
            Log.i(TAG, "decoder ${if (isAvc) "AVC" else "HEVC"} configurado: ${c.name} tentativa $attempt")
        } catch (t: Throwable) {
            runCatching { c?.release() }
            codec = null
            Log.e(TAG, "falha ao configurar (tentativa $attempt)", t)
            YooLog.add("ERROR", "DEC", "falha ao configurar codec: ${t.message}")
            // Tenta a proxima variante em vez de ficar sem video para sempre.
            decoderAttempt = minOf(decoderAttempt + 1, LAST_ATTEMPT)
            consecutiveFailures++
            if (consecutiveFailures >= MAX_CONSECUTIVE_FAILURES) {
                giveUpOnVideo()
            } else {
                synchronized(lock) { reconfigure = true }
            }
        }
    }

    /**
     * Decoder padrao do sistema; nas tentativas de recuperacao tenta primeiro
     * o decodificador de software (AOSP), que costuma aceitar streams que o
     * componente de hardware da MediaTek recusa (issue #27).
     */
    private fun createCodec(mime: String, software: Boolean): MediaCodec {
        if (software) {
            val names = if (mime == MediaFormat.MIMETYPE_VIDEO_HEVC) {
                listOf("c2.android.hevc.decoder", "OMX.google.hevc.decoder")
            } else {
                listOf("c2.android.avc.decoder", "OMX.google.h264.decoder")
            }
            for (name in names) {
                val c = runCatching { MediaCodec.createByCodecName(name) }.getOrNull()
                if (c != null) return c
            }
            YooLog.add("WARN", "DEC", "decoder de software nao disponivel; mantendo hardware")
        }
        return MediaCodec.createDecoderByType(mime)
    }

    private fun nalBytes(nal: ByteArray, startCode: Boolean): ByteArray =
        if (startCode) withStartCode(nal) else nal

    /** Sem recuperacao: avisa a tela e para de tentar (audio continua). */
    private fun giveUpOnVideo() {
        fatalDecoderError = true
        val codecName = if (avc) "H.264" else "H.265 (HEVC)"
        YooLog.add(
            "ERROR", "DEC",
            "decodificador desistiu apos $consecutiveFailures falhas em $codecName"
        )
        onError(
            "este aparelho nao conseguiu decodificar o video em $codecName " +
                "(tentamos hardware e software). O audio continua."
        )
        synchronized(lock) {
            queue.clear()
            reconfigure = false
        }
        releaseCodec()
    }

    private fun releaseCodec() {
        val c = codec ?: return
        codec = null
        runCatching { c.stop() }
        runCatching { c.release() }
    }

    private fun withStartCode(nal: ByteArray): ByteArray {
        val out = ByteArray(startCode.size + nal.size)
        System.arraycopy(startCode, 0, out, 0, startCode.size)
        System.arraycopy(nal, 0, out, startCode.size, nal.size)
        return out
    }

    /** false = o codec falhou e a volta do laco ja vai libera-lo. */
    private fun drainOutputs(c: MediaCodec, info: MediaCodec.BufferInfo): Boolean {
        try {
            while (true) {
                val outIndex = c.dequeueOutputBuffer(info, 0)
                when {
                    outIndex >= 0 -> {
                        // Quadro saiu: a configuracao atual funciona; volta ao
                        // caminho padrao e zera o contador de falhas.
                        consecutiveFailures = 0
                        decoderAttempt = 0
                        if (firstFrame) {
                            Log.i(TAG, "primeiro frame decodificado")
                            YooLog.add("INFO", "DEC", "primeiro frame decodificado")
                            firstFrame = false
                            onFirstFrame?.invoke()
                        }
                        runCatching { c.releaseOutputBuffer(outIndex, true) }
                    }
                    outIndex == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> {
                        val fmt = runCatching { c.outputFormat }.getOrNull()
                        if (fmt != null) {
                            Log.i(TAG, "formato de saida: $fmt")
                            videoSizeOf(fmt)?.let { (w, h) ->
                                if (w > 0 && h > 0) onVideoSize?.invoke(w, h)
                            }
                        }
                    }
                    else -> return true
                }
            }
        } catch (e: Exception) {
            codecFailed(e, "drainOutput")
            return false
        }
    }

    /** Largura/altura reais do quadro, aplicando o crop do decoder se houver. */
    private fun videoSizeOf(fmt: MediaFormat): Pair<Int, Int>? {
        val w = runCatching { fmt.getInteger(MediaFormat.KEY_WIDTH) }.getOrNull() ?: return null
        val h = runCatching { fmt.getInteger(MediaFormat.KEY_HEIGHT) }.getOrNull() ?: return null
        val left = runCatching { fmt.getInteger("crop-left") }.getOrNull()
        val right = runCatching { fmt.getInteger("crop-right") }.getOrNull()
        val top = runCatching { fmt.getInteger("crop-top") }.getOrNull()
        val bottom = runCatching { fmt.getInteger("crop-bottom") }.getOrNull()
        if (left != null && right != null && top != null && bottom != null &&
            right >= left && bottom >= top
        ) {
            val cw = right - left + 1
            val ch = bottom - top + 1
            if (cw > 0 && ch > 0) return cw to ch
        }
        return w to h
    }

    private companion object {
        const val TAG = "YooFree-DEC"
        const val WIDTH = 1920
        const val HEIGHT = 1080
        const val MAX_QUEUE = 60
        const val KEYFRAME_TIMEOUT_MS = 5_000L
        /** 0 = padrao, 1-2 = variantes de CSD, 3 = decoder de software. */
        const val LAST_ATTEMPT = 3
        const val MAX_CONSECUTIVE_FAILURES = 5
        const val NO_OUTPUT_TIMEOUT_MS = 8_000L
    }
}
