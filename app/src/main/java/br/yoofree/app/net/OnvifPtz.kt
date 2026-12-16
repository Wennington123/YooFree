package br.yoofree.app.net

import br.yoofree.app.diag.YooLog
import java.io.IOException
import java.net.ConnectException
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.Executors

/**
 * PTZ ONVIF (SOAP 1.2) para cameras cujo RTSP SET_PARAMETER responde 200 mas
 * nao move (issue #31, firmware 40.01.27). O JHONSMAR confirmou que nesse
 * firmware `ContinuousMove` em http://IP:5000/onvif/ptz_service funciona;
 * Stop/GetStatus nao existem e a camera costuma fechar a conexao sem resposta.
 *
 * Tudo roda numa thread propria: a UI nunca espera HTTP. Falha de rede cai no
 * fallback RTSP do CameraSession.
 */
class OnvifPtz(
    private val host: String,
    private val username: String = "admin",
    private val password: String = "",
    private val port: Int = 5000,
) {
    private val executor = Executors.newSingleThreadExecutor { r ->
        Thread(r, "onvif-ptz").apply { isDaemon = true }
    }
    private val ptzUrl = "http://$host:$port/onvif/ptz_service"
    private val mediaUrl = "http://$host:$port/onvif/media_service"

    @Volatile var token: String = "IPCProfilesToken0"
        private set
    @Volatile var available: Boolean = false
        private set

    fun probe(onDone: (Boolean) -> Unit) {
        executor.execute {
            var ok = false
            var reachable = false
            for (url in listOf(mediaUrl, ptzUrl)) {
                try {
                    val r = soap(url, GET_PROFILES_ACTION, GET_PROFILES_BODY)
                    reachable = true
                    if (r.code in 200..299) {
                        Regex("<(?:\\w+:)?ProfileToken>([^<]+)</(?:\\w+:)?ProfileToken>")
                            .find(r.body)?.groupValues?.get(1)?.trim()?.let { token = it }
                        ok = true
                        break
                    }
                } catch (_: ConnectException) {
                    // porta fechada: nem tenta a proxima URL
                } catch (_: IOException) {
                    // firmware fechou a conexao num metodo que nao suporta:
                    // o servico PTZ pode existir mesmo assim (issue #31).
                    reachable = true
                } catch (_: Throwable) {
                }
            }
            // Se o servico respondeu (ate com fault) mas GetProfiles nao
            // devolveu token, usa o token padrao IPCProfilesToken0: o firmware
            // 40.01.27 aceita ContinuousMove e fecha nos outros metodos.
            if (!ok && reachable) ok = true
            available = ok
            YooLog.add(
                if (ok) "INFO" else "WARN", "ONVIF",
                if (ok) "PTZ disponivel em $ptzUrl (token=$token)"
                else "PTZ ONVIF indisponivel; usando RTSP"
            )
            onDone(ok)
        }
    }

    fun send(command: String, onFail: (() -> Unit) = {}) {
        executor.execute {
            if (!sendSync(command)) onFail()
        }
    }

    fun shutdown() {
        executor.shutdownNow()
    }

    /** true = aceito/executado (ou conexao encerrada apos envio, caso #31). */
    private fun sendSync(command: String): Boolean {
        val body: String
        val action: String
        when (command) {
            "LEFT" -> { body = moveBody(-0.5, 0.0, 0.0); action = MOVE_ACTION }
            "RIGHT" -> { body = moveBody(0.5, 0.0, 0.0); action = MOVE_ACTION }
            "UP" -> { body = moveBody(0.0, 0.5, 0.0); action = MOVE_ACTION }
            "DOWN" -> { body = moveBody(0.0, -0.5, 0.0); action = MOVE_ACTION }
            "ZOOM_IN" -> { body = moveBody(0.0, 0.0, 0.5); action = MOVE_ACTION }
            "ZOOM_OUT" -> { body = moveBody(0.0, 0.0, -0.5); action = MOVE_ACTION }
            "STOP", "ZOOM_STOP" -> { body = stopBody(); action = STOP_ACTION }
            else -> return true
        }
        val started = System.currentTimeMillis()
        return try {
            val r = soap(ptzUrl, action, body)
            YooLog.add(
                if (r.code in 200..299) "INFO" else "WARN", "ONVIF",
                "PTZ $command -> HTTP ${r.code} (${System.currentTimeMillis() - started}ms)"
            )
            r.code in 200..299
        } catch (e: ConnectException) {
            YooLog.add("WARN", "ONVIF", "PTZ $command: ONVIF indisponivel (${e.message})")
            false
        } catch (e: SocketTimeoutException) {
            // A camera as vezes executa o movimento e nao responde nada.
            YooLog.add("INFO", "ONVIF", "PTZ $command enviado (sem resposta em ${System.currentTimeMillis() - started}ms)")
            true
        } catch (e: IOException) {
            // Firmware fecha a conexao em vez de devolver fault (issue #31).
            YooLog.add("INFO", "ONVIF", "PTZ $command: conexao encerrada apos envio (${e.message})")
            true
        } catch (e: Throwable) {
            YooLog.add("WARN", "ONVIF", "PTZ $command falhou: ${e.message}")
            false
        }
    }

    private data class Resp(val code: Int, val body: String)

    private fun soap(url: String, action: String, body: String): Resp {
        var auth: String? = null
        var attempt = 0
        while (true) {
            attempt++
            val conn = (URL(url).openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 1500
                readTimeout = 1500
                doOutput = true
                setRequestProperty("Content-Type", "application/soap+xml; charset=utf-8; action=\"$action\"")
                setRequestProperty("SOAPAction", "\"$action\"")
                setRequestProperty("User-Agent", "YooFree")
                auth?.let { setRequestProperty("Authorization", it) }
            }
            try {
                conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
                val code = conn.responseCode
                val text = (if (code in 200..299) conn.inputStream else conn.errorStream)
                    ?.bufferedReader()?.use { it.readText() }.orEmpty()
                if (code == 401 && attempt == 1 && password.isNotEmpty()) {
                    val challenge = conn.getHeaderField("WWW-Authenticate").orEmpty()
                    auth = buildAuth(challenge, url)
                    if (auth != null) continue
                }
                return Resp(code, text)
            } finally {
                conn.disconnect()
            }
        }
    }

    private fun buildAuth(challenge: String, url: String): String? {
        if (challenge.startsWith("Basic", ignoreCase = true)) {
            val raw = "$username:$password".toByteArray(Charsets.UTF_8)
            return "Basic " + android.util.Base64.encodeToString(raw, android.util.Base64.NO_WRAP)
        }
        if (!challenge.startsWith("Digest", ignoreCase = true)) return null
        fun param(name: String): String? = Regex("(?i)$name=\"([^\"]*)\"").find(challenge)?.groupValues?.get(1)
        val realm = param("realm") ?: return null
        val nonce = param("nonce") ?: return null
        val qop = param("qop")?.split(',')?.map { it.trim() }?.firstOrNull { it == "auth" }
        val path = runCatching { URL(url).path.ifEmpty { "/" } }.getOrDefault("/")
        val nc = "00000001"
        val cnonce = "yoofree1"
        val ha1 = md5("$username:$realm:$password")
        val ha2 = md5("POST:$path")
        val response = if (qop != null) md5("$ha1:$nonce:$nc:$cnonce:$qop:$ha2") else md5("$ha1:$nonce:$ha2")
        val sb = StringBuilder("Digest ")
            .append("username=\"").append(username).append("\", ")
            .append("realm=\"").append(realm).append("\", ")
            .append("nonce=\"").append(nonce).append("\", ")
            .append("uri=\"").append(path).append("\", ")
            .append("response=\"").append(response).append("\"")
        if (qop != null) sb.append(", qop=").append(qop).append(", nc=").append(nc).append(", cnonce=\"").append(cnonce).append("\"")
        return sb.toString()
    }

    private fun md5(s: String): String =
        MessageDigest.getInstance("MD5").digest(s.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }

    private fun moveBody(x: Double, y: Double, zoom: Double): String {
        val panTilt = if (x != 0.0 || y != 0.0) "<tt:PanTilt x=\"%.2f\" y=\"%.2f\"/>".format(x, y) else ""
        val z = if (zoom != 0.0) "<tt:Zoom x=\"%.2f\"/>".format(zoom) else ""
        return SOAP_HEAD + "<tptz:ContinuousMove xmlns:tptz=\"http://www.onvif.org/ver20/ptz/wsdl\" xmlns:tt=\"http://www.onvif.org/ver10/schema\">" +
            "<tptz:ProfileToken>$token</tptz:ProfileToken>" +
            "<tptz:Velocity>$panTilt$z</tptz:Velocity>" +
            "</tptz:ContinuousMove>" + SOAP_TAIL
    }

    private fun stopBody(): String =
        SOAP_HEAD + "<tptz:Stop xmlns:tptz=\"http://www.onvif.org/ver20/ptz/wsdl\" xmlns:tt=\"http://www.onvif.org/ver10/schema\">" +
            "<tptz:ProfileToken>$token</tptz:ProfileToken>" +
            "<tptz:PanTilt>true</tptz:PanTilt><tptz:Zoom>true</tptz:Zoom>" +
            "</tptz:Stop>" + SOAP_TAIL

    private companion object {
        const val MOVE_ACTION = "http://www.onvif.org/ver20/ptz/wsdl/ContinuousMove"
        const val STOP_ACTION = "http://www.onvif.org/ver20/ptz/wsdl/Stop"
        const val GET_PROFILES_ACTION = "http://www.onvif.org/ver10/media/wsdl/GetProfiles"
        const val SOAP_HEAD = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>" +
            "<s:Envelope xmlns:s=\"http://www.w3.org/2003/05/soap-envelope\"><s:Body>"
        const val SOAP_TAIL = "</s:Body></s:Envelope>"
        const val GET_PROFILES_BODY = SOAP_HEAD +
            "<trt:GetProfiles xmlns:trt=\"http://www.onvif.org/ver10/media/wsdl\" xmlns:tt=\"http://www.onvif.org/ver10/schema\"/>" +
            SOAP_TAIL
    }
}
