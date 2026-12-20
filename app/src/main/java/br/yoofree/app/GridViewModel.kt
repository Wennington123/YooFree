package br.yoofree.app

import android.app.Application
import android.content.Context
import android.os.Handler
import android.os.Looper
import android.view.Surface
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import br.yoofree.app.diag.YooLog
import br.yoofree.app.net.NetAddress
import org.json.JSONArray
import org.json.JSONObject

/** Camera cadastrada na grade: endereco + senha opcional do RTSP. */
data class GridCamera(val host: String, val password: String)

/** Estado visivel de uma celula da grade (a UI observa estes campos). */
class GridCell(val index: Int, val host: String) {
    var status by mutableStateOf("")
    var connected by mutableStateOf(false)
    /** Ha video de verdade na celula (primeiro frame decodificado). */
    var streaming by mutableStateOf(false)
    internal var session: CameraSession? = null
}

/**
 * Motor da grade 2x2: uma [CameraSession] por celula, todas independentes.
 *
 * O endereco das cameras fica gravado no SharedPreferences ("cameras", JSON) —
 * no reboot a UI recria as celulas e [setCellSurface] religa cada sessao assim
 * que a superficie dela aparece, sem ninguem tocar em nada.
 *
 * Grade nao tem audio nem PTZ: monitoramento. Audio/PTZ ficam na tela unica.
 */
class GridViewModel(app: Application) : AndroidViewModel(app) {

    private val res = app.resources
    private val prefs = app.getSharedPreferences("yoofree", Context.MODE_PRIVATE)
    private val main = Handler(Looper.getMainLooper())

    /** Lista salva (max 4). Fonte de verdade = prefs "cameras". */
    var cameras: List<GridCamera> = loadCameras()
        private set

    var cells by mutableStateOf<List<GridCell>>(emptyList())
        private set

    /** Celula em tela cheia (-1 = grade 2x2 completa). */
    var focused by mutableStateOf(-1)

    /** Surfaces atuais por celula (sobrevivem a reconstrucao das celulas). */
    private val surfaces = arrayOfNulls<Surface>(4)

    /**
     * Geracao da lista: cada disconnectAll/saveCamara invalida os agendamentos
     * de conexao pendentes (sem isso um connect atrasado religaria uma camera
     * que ninguem esta mais vendo).
     */
    private var gen = 0

    @Volatile private var foreground = true

    val anyConnected: Boolean get() = cells.any { it.connected }
    val liveCount: Int get() = cells.count { it.streaming }

    init {
        rebuildCells()
    }

    private fun loadCameras(): List<GridCamera> = runCatching {
        val arr = JSONArray(prefs.getString("cameras", "[]") ?: "[]")
        val out = ArrayList<GridCamera>(4)
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            val h = o.optString("host").trim()
            if (h.isNotEmpty()) out.add(GridCamera(h, o.optString("password")))
        }
        out.take(4)
    }.getOrDefault(emptyList())

    /** Sempre 4 celulas: sem camera cadastrada = slot livre (convida a editar). */
    private fun rebuildCells() {
        cells = (0 until 4).map { i ->
            val host = cameras.getOrNull(i)?.host ?: ""
            GridCell(i, host).also {
                if (host.isBlank()) it.status = res.getString(R.string.grid_slot_empty)
            }
        }
    }

    /**
     * Surface nova para a celula (TextureView dela ou da tela cheia).
     * Surface != null tambem dispara a auto-conexao da celula — e isso que
     * religa tudo no boot, na ordem em que as superficies aparecem.
     *
     * A conexao e ESCALONADA (2s por celula): criar 4 MediaCodec no mesmo
     * instante estoura a RAM real do box de 1 GB e o lowmemorykiller mata o
     * app em primeiro plano. Escalonado, o pico vira patamar.
     */
    fun setCellSurface(index: Int, surface: Surface?) {
        if (index !in 0..3) return
        if (surface == surfaces[index]) return
        surfaces[index] = surface
        cells.getOrNull(index)?.session?.setSurface(surface)
        if (surface != null) {
            val g = gen
            main.postDelayed({ if (g == gen) tryConnectCell(index) }, CONNECT_STAGGER_MS * index)
        }
    }

    /** Conecta a celula com a camera cadastrada nela (auto + manual). */
    fun tryConnectCell(index: Int) {
        val cell = cells.getOrNull(index) ?: return
        if (cell.connected) return
        if (surfaces[index] == null) return
        val cam = cameras.getOrNull(index) ?: return
        val addr = NetAddress.parse(cam.host) ?: run {
            cell.status = res.getString(R.string.status_invalid_address)
            return
        }
        val pass = addr.password ?: cam.password
        val path = addr.path ?: if (addr.port == 10554 || addr.port == 10555) "tcp/av0_0" else "onvif1"
        YooLog.add("INFO", "GRID", "celula ${index + 1}: conectando ${addr.host}:${addr.port} path=$path")
        val s = CameraSession(
            getApplication(), addr.host, addr.port, pass,
            username = addr.username, path = path,
            ptzMode = "auto", enablePtz = false,
        ) { msg -> main.post { if (cells.getOrNull(index) === cell) cell.status = msg } }
        s.onFirstFrame = { main.post { if (cells.getOrNull(index) === cell) cell.streaming = true } }
        s.onLost = { main.post { if (cells.getOrNull(index) === cell) cell.streaming = false } }
        s.onEnded = { main.post {
            val c = cells.getOrNull(index)
            if (c === cell) {
                cell.session?.disconnect()
                cell.session = null
                cell.connected = false
                cell.streaming = false
            }
        } }
        cell.session?.disconnect()
        cell.session = s
        cell.status = ""
        s.setAudioEnabled(false) // grade: sem audio (tela unica cuida dele)
        s.setSurface(surfaces[index])
        s.setRetryAllowed(foreground)
        s.connect()
        cell.connected = true
    }

    fun disconnectAll() {
        gen++
        cells.forEach { cell ->
            cell.session?.disconnect()
            cell.session = null
            cell.connected = false
            cell.streaming = false
            if (cell.host.isBlank()) cell.status = res.getString(R.string.grid_slot_empty)
        }
        YooLog.add("INFO", "GRID", "todas as celulas desconectadas")
    }

    /** App saiu da tela: segura as reconexoes (mesma politica da tela unica). */
    fun setForeground(value: Boolean) {
        foreground = value
        cells.forEach { it.session?.setRetryAllowed(value) }
    }

    /**
     * Salva a lista nova (max 4) e religa as celulas com as surfaces atuais.
     * [focused] volta para a grade: a tela cheia pode apontar para outro slot.
     */
    fun saveCameras(list: List<GridCamera>) {
        val cleaned = list
            .filter { it.host.isNotBlank() }
            .take(4)
        val arr = JSONArray()
        cleaned.forEach {
            arr.put(JSONObject().put("host", it.host.trim()).put("password", it.password))
        }
        prefs.edit().putString("cameras", arr.toString()).apply()
        cameras = cleaned
        disconnectAll()
        rebuildCells()
        focused = -1
        // As surfaces existentes continuam validas (TextureViews nao mudaram):
        // religa escalonado, sem esperar um novo onSurfaceTextureAvailable.
        surfaces.forEachIndexed { i, s ->
            if (s != null) {
                val g = gen
                main.postDelayed({ if (g == gen) tryConnectCell(i) }, CONNECT_STAGGER_MS * i)
            }
        }
        YooLog.add("INFO", "GRID", "lista salva: ${cleaned.size} camera(s)")
    }

    override fun onCleared() {
        gen++
        cells.forEach { it.session?.disconnect(); it.session = null }
    }

    private companion object {
        /** Intervalo entre conexoes das celulas (pico de RAM do MediaCodec). */
        const val CONNECT_STAGGER_MS = 2_000L
    }
}
