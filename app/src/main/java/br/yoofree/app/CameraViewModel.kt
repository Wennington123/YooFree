package br.yoofree.app

import android.app.Application
import android.content.Context
import android.net.wifi.WifiManager
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.view.Surface
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import br.yoofree.app.diag.YooLog
import br.yoofree.app.net.CameraProbe
import br.yoofree.app.net.LanScanner
import br.yoofree.app.net.NetAddress

/**
 * Guarda a sessao da camera fora da Activity, para sobreviver a rotacao de tela
 * (a Activity recria na rotacao; o stream continua aqui).
 */
class CameraViewModel(app: Application) : AndroidViewModel(app) {

    private val res = app.resources
    private val prefs = app.getSharedPreferences("yoofree", Context.MODE_PRIVATE)

    /** Endereco/senha persistidos: sobrevivem ao processo ser morto (TV boxes). */
    var host by mutableStateOf(prefs.getString("host", "") ?: "")
    var password by mutableStateOf(prefs.getString("pass", "") ?: "")
    var status by mutableStateOf(res.getString(R.string.status_stopped))
    var connected by mutableStateOf(false)
    /** Ha video de verdade na tela (primeiro frame decodificado). */
    var streaming by mutableStateOf(false)
    var recording by mutableStateOf(false)
    var zoom by mutableStateOf(1.0f)
    var offsetX by mutableStateOf(0f)
    var offsetY by mutableStateOf(0f)
    var rotation by mutableStateOf(0)
    /** Dimensoes reais do quadro decodificado (0 = ainda desconhecidas). */
    var videoW by mutableStateOf(0)
    var videoH by mutableStateOf(0)
    var scanning by mutableStateOf(false)
    var foundHosts by mutableStateOf(listOf<String>())
    /** Mute persistido (issue #64): sobrevive ao processo ser morto. */
    var audioOn by mutableStateOf(prefs.getBoolean("audioOn", true))

    /** Cameras salvas na tela unica (persistidas em "savedCameras", JSON). */
    var savedCameras by mutableStateOf(SavedCamerasStore.load(prefs))
        private set
    /** Estado da ultima checagem de alcance de cada camera salva (host -> estado). */
    var savedStatus by mutableStateOf<Map<String, SavedCameraState>>(emptyMap())
        private set
    private var probeGen = 0

    init {
        // Restauracao do ultimo endereco salvo: em TV box o app morre no
        // reboot e precisa voltar conectado sem ninguem digitar nada.
        if (host.isNotBlank()) {
            YooLog.add("INFO", "SES", "endereco restaurado dos prefs: $host")
        }
        // Migracao: quem ja usava a tela unica ganha a ultima camera na lista.
        if (savedCameras.isEmpty() && NetAddress.parse(host) != null) {
            savedCameras = SavedCamerasStore.upsert(emptyList(), host, password)
            SavedCamerasStore.save(prefs, savedCameras)
        }
    }

    /**
     * Auto-conexao: conecta se ha endereco salvo e nenhuma sessao viva.
     * Chamado quando a superfice de video fica pronta (setSurface).
     */
    fun tryAutoConnect() {
        if (connected) return
        if (host.isBlank() || NetAddress.parse(host) == null) return
        YooLog.add("INFO", "SES", "auto-conexao com endereco salvo $host")
        toggleConnection()
    }

    /** Câmera de cabeça pra baixo: inverte os comandos PTZ. */
    var ptzInvert by mutableStateOf(false)
    /** auto / rtsp / onvif (issue #31). */
    var ptzMode by mutableStateOf("auto")
    /** 3+ quedas em 10 min: sugere liberar o app da economia de bateria. */
    var batteryHint by mutableStateOf(false)
    private val dropTimes = ArrayDeque<Long>()

    // Tamanho da area de video e do quadro letterboxed (geometria, nao UI).
    var viewW = 0f
    var viewH = 0f
    var videoBoxW = 0f
    var videoBoxH = 0f

    private var scanner: LanScanner? = null
    private val main = Handler(Looper.getMainLooper())

    private var session: CameraSession? = null
    private var currentSurface: Surface? = null
    @Volatile private var foreground = true

    fun setSurface(surface: Surface?) {
        currentSurface = surface
        session?.setSurface(surface)
    }

    fun toggleConnection() {
        if (connected) {
            cancelRepeat()
            session?.disconnect()
            session = null
            connected = false
            streaming = false
            recording = false
        } else {
            val addr = NetAddress.parse(host)
            if (addr == null) {
                status = res.getString(R.string.status_invalid_address)
                return
            }
            // Endereco/senha persistidos em qualquer caminho de conexao (#64):
            // no proximo boot o app reconecta sozinho (TV boxes).
            prefs.edit().putString("host", host).putString("pass", password).apply()
            rememberCamera(host, password)
            YooLog.add("INFO", "SES", "endereco salvo nos prefs: $host")
            val pass = addr.password ?: password.trim()
            val path = addr.path ?: if (addr.port == 10554 || addr.port == 10555) "tcp/av0_0" else "onvif1"
            YooLog.add(
                "INFO", "SES",
                "conectando ${addr.host}:${addr.port} path=$path user=${addr.username}" +
                    " modo_ptz=$ptzMode"
            )
            // O status chega da thread do RTSP: publicar em Compose de la
            // desalinha o snapshot. Sempre pela main.
            val s = CameraSession(
                getApplication(), addr.host, addr.port, pass,
                username = addr.username, path = path, ptzMode = ptzMode,
            ) { msg ->
                main.post { status = msg }
            }
            s.onFirstFrame = { main.post { streaming = true } }
            s.onVideoSize = { w, h ->
                main.post {
                    if (w > 0 && h > 0) {
                        videoW = w
                        videoH = h
                    }
                }
            }
            s.onLost = {
                main.post {
                    streaming = false
                    noteDrop()
                }
            }
            s.onEnded = {
                main.post {
                    // Sessao acabou (desistiu ou desconectou): encerra decoder e
                    // audio desta sessao e volta o botao para "conectar".
                    cancelRepeat()
                    session?.disconnect()
                    session = null
                    connected = false
                    streaming = false
                    recording = false
                }
            }
            s.setRetryAllowed(foreground)
            session = s
            // O Surface do TextureView normalmente ja existe antes de conectar.
            s.setSurface(currentSurface)
            s.setAudioEnabled(audioOn)
            s.connect()
            connected = true
        }
    }

    /**
     * O app saiu da tela: segura as reconexoes em vez de bater na camera de 2
     * em 2 segundos. O stream que ja esta de pe continua.
     */
    fun setAppForeground(value: Boolean) {
        foreground = value
        session?.setRetryAllowed(value)
    }

    private fun noteDrop() {
        val now = System.currentTimeMillis()
        dropTimes.addLast(now)
        while (dropTimes.isNotEmpty() && now - dropTimes.first() > 10 * 60_000L) dropTimes.removeFirst()
        if (dropTimes.size >= 3 && !batteryHint) {
            batteryHint = true
            YooLog.add("WARN", "SES", "3 quedas em 10 min; sugerindo liberar da economia de bateria")
        }
    }

    fun toggleRecording() {
        val s = session ?: return
        recording = s.toggleRecording()
    }

    fun ptz(command: String) {
        session?.ptz(invertPtz(command))
    }

    /**
     * Botao PTZ pressionado (issue #29): o comando sai no toque e repete
     * enquanto o dedo fica no botao — movimento continuo, em vez de um
     * degrau solto no ACTION_UP. [ptzStop] manda a parada no gesto de soltar.
     */
    fun ptzStart(direction: String) {
        YooLog.add("INFO", "PTZ", "toque DOWN $direction")
        beginRepeat(invertPtz(direction), "STOP")
    }

    /** Botao PTZ solto: para a repeticao e manda o STOP guardado. */
    fun ptzStop(direction: String) {
        YooLog.add("INFO", "PTZ", "toque UP $direction")
        endRepeat(invertPtz(direction))
    }

    /**
     * Zoom da CAMERA (otico/digital do firmware) por botao segurado — antes os
     * botoes +/- so faziam zoom digital da tela e nada era enviado (issue #29).
     * [zoomIn] true = ZOOM_IN, false = ZOOM_OUT.
     */
    fun cameraZoomStart(zoomIn: Boolean) {
        val cmd = if (zoomIn) "ZOOM_IN" else "ZOOM_OUT"
        YooLog.add("INFO", "PTZ", "toque DOWN $cmd")
        beginRepeat(cmd, "ZOOM_STOP")
    }

    fun cameraZoomStop(zoomIn: Boolean) {
        val cmd = if (zoomIn) "ZOOM_IN" else "ZOOM_OUT"
        YooLog.add("INFO", "PTZ", "toque UP $cmd")
        endRepeat(cmd)
    }

    private fun invertPtz(command: String): String = if (ptzInvert) when (command) {
        "UP" -> "DOWN"
        "DOWN" -> "UP"
        "LEFT" -> "RIGHT"
        "RIGHT" -> "LEFT"
        else -> command
    } else command

    /** Comando em repeticao no momento (null = nenhum botao segurado). */
    private var repeatCommand: String? = null
    private var repeatStopCmd = "STOP"
    private var repeatRunnable: Runnable? = null
    private var repeatStartedAt = 0L

    private fun beginRepeat(cmd: String, stopCmd: String) {
        if (repeatCommand == cmd) return
        // Segundo botao apertado com o primeiro ainda preso: o primeiro ganha
        // um STOP e o novo assume (nao deixar dois comandos se alternando).
        endRepeat(sendStop = true)
        repeatStopCmd = stopCmd
        repeatCommand = cmd
        repeatStartedAt = System.currentTimeMillis()
        session?.ptz(cmd)
        val r = object : Runnable {
            override fun run() {
                if (repeatCommand == cmd) {
                    session?.ptz(cmd)
                    main.postDelayed(this, PTZ_REPEAT_MS)
                }
            }
        }
        repeatRunnable = r
        main.postDelayed(r, PTZ_REPEAT_MS)
    }

    private fun endRepeat(cmd: String? = null, sendStop: Boolean = true) {
        val active = repeatCommand ?: return
        if (cmd != null && cmd != active) return // soltou um botao que ja nao esta ativo
        repeatRunnable?.let { main.removeCallbacks(it) }
        repeatRunnable = null
        repeatCommand = null
        val dur = if (repeatStartedAt > 0) System.currentTimeMillis() - repeatStartedAt else 0L
        repeatStartedAt = 0L
        YooLog.add(
            "INFO", "PTZ",
            "fim $active (${dur}ms)" + if (sendStop) "; enviando $repeatStopCmd" else ""
        )
        if (sendStop) session?.ptz(repeatStopCmd)
    }

    /** Sessao acabou: cala a repeticao sem mandar STOP (nao ha pra quem enviar). */
    private fun cancelRepeat() = endRepeat(sendStop = false)

    fun toggleAudio() {
        audioOn = !audioOn
        prefs.edit().putBoolean("audioOn", audioOn).apply()
        session?.setAudioEnabled(audioOn)
    }

    /** Zoom pelos botoes +/-: centrado no meio do quadro. */
    fun zoomBy(delta: Float) {
        if (viewW <= 0f || viewH <= 0f) {
            zoom = (zoom + delta).coerceIn(1f, MAX_ZOOM)
            return
        }
        applyGesture((zoom + delta) / zoom, 0f, 0f, viewW / 2f, viewH / 2f)
    }

    /**
     * Zoom por gesto (pinch): fator multiplicativo ancorado no ponto sob os
     * dedos (centroid), com arrasto (pan) junto, travado pra nao mostrar borda.
     */
    fun applyGesture(zoomChange: Float, panX: Float, panY: Float, cx: Float, cy: Float) {
        val w = viewW
        val h = viewH
        if (w <= 0f || h <= 0f) return
        val newZoom = (zoom * zoomChange).coerceIn(1f, MAX_ZOOM)
        val f = newZoom / zoom
        val dx = cx - w / 2f
        val dy = cy - h / 2f
        val nx = offsetX * f + dx * (1f - f) + panX
        val ny = offsetY * f + dy * (1f - f) + panY
        zoom = newZoom
        // O conteudo visivel e o box 16:9 (letterbox); o pan so pode revelar
        // ate as bordas desse conteudo dentro da area total da tela.
        val boxW = if (videoBoxW > 0f) videoBoxW else w
        val boxH = if (videoBoxH > 0f) videoBoxH else h
        val contentW = newZoom * boxW
        val contentH = newZoom * boxH
        val maxX = ((contentW - w) / 2f).coerceAtLeast(0f)
        val maxY = ((contentH - h) / 2f).coerceAtLeast(0f)
        offsetX = nx.coerceIn(-maxX, maxX)
        offsetY = ny.coerceIn(-maxY, maxY)
    }

    /** Toque duplo: alterna entre 1x e 2x ancorado no ponto tocado. */
    fun onDoubleTap(x: Float, y: Float) {
        if (zoom > 1.01f) {
            resetView()
        } else {
            applyGesture(2f, 0f, 0f, x, y)
        }
    }

    fun resetView() {
        zoom = 1f
        offsetX = 0f
        offsetY = 0f
    }

    fun cycleRotation() {
        rotation = (rotation + 90) % 360
        offsetX = 0f
        offsetY = 0f
    }

    fun onSurfaceReady(): Boolean = connected

    /** Campos extras do relatorio de diagnostico v2 (tela, Doze, Wi-Fi, etc). */
    fun diagExtra(): Map<String, String> {
        val app = getApplication<Application>()
        val out = LinkedHashMap<String, String>()
        val pm = app.getSystemService(Context.POWER_SERVICE) as? PowerManager
        if (pm != null) {
            out[res.getString(R.string.report_screen)] = if (pm.isInteractive) "on" else "off"
            out[res.getString(R.string.report_doze)] =
                if (android.os.Build.VERSION.SDK_INT >= 23) pm.isDeviceIdleMode.toString() else "?"
            out[res.getString(R.string.report_battery_opt)] =
                if (android.os.Build.VERSION.SDK_INT >= 23)
                    (!pm.isIgnoringBatteryOptimizations(app.packageName)).toString() else "?"
        }
        val wifi = app.applicationContext.getSystemService(Context.WIFI_SERVICE) as? WifiManager
        runCatching {
            @Suppress("DEPRECATION")
            val info = wifi?.connectionInfo ?: return@runCatching
            out[res.getString(R.string.report_wifi)] =
                "rssi=${info.rssi}dBm link=${info.linkSpeed}Mbps"
        }
        out[res.getString(R.string.report_ptz_mode)] = ptzMode
        return out
    }

    /** Varre a rede local atras de cameras RTSP. Resultado vai para foundHosts. */
    fun scanNetwork() {
        if (scanning) {
            scanner?.cancel()
            scanner = null
            scanning = false
            status = res.getString(R.string.status_scan_cancelled)
            return
        }
        foundHosts = emptyList()
        scanning = true
        status = res.getString(R.string.status_scanning)
        val s = LanScanner(
            onFound = { ip ->
                main.post {
                    foundHosts = foundHosts + ip
                    status = res.getString(R.string.status_camera_found, ip)
                }
            },
            onDone = {
                main.post {
                    scanning = false
                    scanner = null
                    if (foundHosts.isEmpty()) status = res.getString(R.string.status_no_camera) else
                        status = res.getString(R.string.status_pick_ip)
                }
            }
        )
        scanner = s
        s.start()
    }

    /** Salva a camera atual na lista (usado ao conectar). */
    private fun rememberCamera(host: String, password: String) {
        val updated = SavedCamerasStore.upsert(savedCameras, host, password)
        if (updated == savedCameras) return
        savedCameras = updated
        SavedCamerasStore.save(prefs, updated)
        YooLog.add("INFO", "SES", "camera salva na lista: ${host.trim()} (${updated.size})")
    }

    /** Remove uma camera salva da lista. */
    fun removeSavedCamera(host: String) {
        val updated = savedCameras.filter { it.host != host }
        if (updated.size == savedCameras.size) return
        savedCameras = updated
        SavedCamerasStore.save(prefs, updated)
        savedStatus = savedStatus - host
        probeGen++
    }

    /**
     * Checa em paralelo se cada camera salva responde RTSP no endereco salvo.
     * Usa o socket normal do aparelho: funciona na LAN e por VPN (Tailscale),
     * por isso a lista continua util fora de casa.
     */
    fun checkSavedCameras() {
        val list = savedCameras
        val gen = ++probeGen
        if (list.isEmpty()) {
            savedStatus = emptyMap()
            return
        }
        savedStatus = list.associate { it.host to SavedCameraState.CHECKING }
        for (cam in list) {
            Thread({
                val addr = NetAddress.parse(cam.host)
                val ok = addr != null && CameraProbe.isReachable(addr)
                main.post {
                    if (gen == probeGen) {
                        savedStatus = savedStatus +
                            (cam.host to if (ok) SavedCameraState.ONLINE else SavedCameraState.OFFLINE)
                    }
                }
            }, "saved-camera-probe").apply { isDaemon = true }.start()
        }
    }

    override fun onCleared() {
        scanner?.cancel()
        cancelRepeat()
        session?.disconnect()
        session = null
    }

    private companion object {
        const val MAX_ZOOM = 5f
        /** Repeticao do comando enquanto o botao fica pressionado. */
        const val PTZ_REPEAT_MS = 400L
    }
}
