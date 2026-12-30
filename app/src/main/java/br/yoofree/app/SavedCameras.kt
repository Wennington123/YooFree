package br.yoofree.app

import android.content.SharedPreferences
import br.yoofree.app.net.NetAddress
import org.json.JSONArray
import org.json.JSONObject

/** Camera salva na tela unica: endereco (como digitado) + senha opcional. */
data class SavedCamera(val host: String, val password: String = "")

/** Resultado da checagem de alcance de uma camera salva (funciona tambem por VPN). */
enum class SavedCameraState { CHECKING, ONLINE, OFFLINE }

/**
 * Persiste a lista de cameras salvas da tela unica em SharedPreferences (JSON),
 * no mesmo padrao da lista da grade ("cameras").
 */
object SavedCamerasStore {
    private const val KEY = "savedCameras"
    private const val MAX = 24

    fun load(prefs: SharedPreferences): List<SavedCamera> =
        parse(prefs.getString(KEY, null))

    fun save(prefs: SharedPreferences, list: List<SavedCamera>) {
        prefs.edit().putString(KEY, encode(list)).apply()
    }

    /** Junta a camera atual na frente da lista (atualiza senha e remove duplicata). */
    fun upsert(list: List<SavedCamera>, host: String, password: String): List<SavedCamera> {
        val h = host.trim()
        val p = password.trim()
        if (NetAddress.parse(h) == null) return list
        return (listOf(SavedCamera(h, p)) + list.filter { it.host.trim() != h }).take(MAX)
    }

    internal fun parse(raw: String?): List<SavedCamera> = runCatching {
        val arr = JSONArray(raw ?: "[]")
        val out = ArrayList<SavedCamera>(arr.length())
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            val host = o.optString("host").trim()
            if (host.isNotEmpty()) out.add(SavedCamera(host, o.optString("password")))
        }
        out.take(MAX)
    }.getOrDefault(emptyList())

    internal fun encode(list: List<SavedCamera>): String {
        val arr = JSONArray()
        for (c in list) arr.put(JSONObject().put("host", c.host).put("password", c.password))
        return arr.toString()
    }
}
