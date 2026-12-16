package br.yoofree.app.net

import br.yoofree.app.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/**
 * Verificacao manual de atualizacao (botao em Configuracoes).
 *
 * Faz UMA requisicao ao GitHub, so quando o usuario toca no botao: o projeto
 * nao tem telemetria nem checagem em segundo plano. A lista de releases e
 * filtrada por tags `vX.Y.Z` (as releases do desktop usam `desktop-vX.Y.Z`).
 */
object UpdateChecker {

    private const val RELEASES_API =
        "https://api.github.com/repos/Wennington123/YooFree/releases?per_page=30"

    /** APK assinado mais recente (alias rolling atualizado a cada release). */
    const val APK_URL =
        "https://github.com/Wennington123/YooFree/releases/download/android-latest/YooFree.apk"

    const val RELEASES_PAGE = "https://github.com/Wennington123/YooFree/releases"

    data class Update(val version: String)

    /** null = ja esta na ultima; Update = ha versao nova. */
    suspend fun check(): Result<Update?> = withContext(Dispatchers.IO) {
        runCatching { checkNow() }
    }

    /** Versao bloqueante, usada pelo JobScheduler (fora da main thread). */
    fun checkNow(): Update? {
        val conn = (URL(RELEASES_API).openConnection() as HttpURLConnection).apply {
            connectTimeout = 8_000
            readTimeout = 8_000
            setRequestProperty("Accept", "application/vnd.github+json")
            setRequestProperty("User-Agent", "YooFree/${BuildConfig.VERSION_NAME}")
        }
        try {
            if (conn.responseCode !in 200..299) throw IOException("HTTP ${conn.responseCode}")
            val body = conn.inputStream.bufferedReader().use { it.readText() }
            val releases = JSONArray(body)
            var best: IntArray? = null
            for (i in 0 until releases.length()) {
                val r = releases.getJSONObject(i)
                if (r.optBoolean("draft") || r.optBoolean("prerelease")) continue
                val tag = r.optString("tag_name").trim()
                val m = Regex("^v(\\d+)\\.(\\d+)\\.(\\d+)$").find(tag) ?: continue
                val parts = m.groupValues.drop(1).map { it.toInt() }.toIntArray()
                if (best == null || isNewer(parts, best!!)) best = parts
            }
            val latest = best ?: return null
            val current = parse(BuildConfig.VERSION_NAME) ?: return null
            return if (isNewer(latest, current)) Update(latest.joinToString(".")) else null
        } finally {
            conn.disconnect()
        }
    }

    private fun parse(version: String): IntArray? =
        version.trim().split('.').mapNotNull { it.takeWhile(Char::isDigit).toIntOrNull() }
            .takeIf { it.size == 3 }?.toIntArray()

    internal fun isNewer(a: IntArray, b: IntArray): Boolean {
        for (i in 0 until 3) {
            if (a[i] != b[i]) return a[i] > b[i]
        }
        return false
    }
}
