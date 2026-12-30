package br.yoofree.app.net

import br.yoofree.app.diag.YooLog
import java.io.IOException
import java.net.ConnectException
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL
import java.security.MessageDigest
import java.util.Locale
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
                    val r = sendWithFallback(url, GET_PROFILES_ACTION, onvifGetProfilesBody())
                    reachable = true
                    if (r.code in 200..299 && onvifFaultMessage(r.body, password) == null) {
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
            "LEFT" -> { body = onvifMoveBody(-0.5, 0.0, 0.0, token); action = MOVE_ACTION }
            "RIGHT" -> { body = onvifMoveBody(0.5, 0.0, 0.0, token); action = MOVE_ACTION }
            "UP" -> { body = onvifMoveBody(0.0, 0.5, 0.0, token); action = MOVE_ACTION }
            "DOWN" -> { body = onvifMoveBody(0.0, -0.5, 0.0, token); action = MOVE_ACTION }
            "ZOOM_IN" -> { body = onvifMoveBody(0.0, 0.0, 0.5, token); action = MOVE_ACTION }
            "ZOOM_OUT" -> { body = onvifMoveBody(0.0, 0.0, -0.5, token); action = MOVE_ACTION }
            "STOP", "ZOOM_STOP" -> { body = onvifStopBody(token); action = STOP_ACTION }
            else -> return true
        }
        val started = System.currentTimeMillis()
        return try {
            val r = sendWithFallback(ptzUrl, action, body)
            val fault = onvifFaultMessage(r.body, password)
            if (fault != null) {
                YooLog.add("WARN", "ONVIF", "PTZ $command SOAP Fault: $fault")
            }
            val accepted = r.code in 200..299 && fault == null
            YooLog.add(
                if (accepted) "INFO" else "WARN", "ONVIF",
                "PTZ $command -> HTTP ${r.code} (${System.currentTimeMillis() - started}ms)"
            )
            accepted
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

    /**
     * Envia o SOAP com WS-Security UsernameToken (quando ha senha) e, se o
     * firmware devolver Fault ou fechar a conexao, tenta de novo sem o header.
     */
    private fun sendWithFallback(url: String, action: String, innerBody: String): Resp {
        val variants = if (password.isNotEmpty()) listOf(true, false) else listOf(false)
        var last: Resp? = null
        var lastError: IOException? = null
        for (withSecurity in variants) {
            try {
                val security = if (withSecurity) onvifSecurityHeader(username, password) else null
                val r = soap(url, action, onvifEnvelope(innerBody, security))
                last = r
                val fault = onvifFaultMessage(r.body, password)
                if (fault != null) {
                    YooLog.add(
                        "WARN", "ONVIF",
                        "SOAP Fault${if (withSecurity) " (com WS-Security)" else ""}: $fault"
                    )
                    if (withSecurity) continue
                    return r
                }
                if (r.code in 200..299 || !withSecurity) return r
                YooLog.add("WARN", "ONVIF", "SOAP HTTP ${r.code} com WS-Security; tentando sem")
            } catch (e: IOException) {
                lastError = e
                if (!withSecurity) throw e
                YooLog.add("WARN", "ONVIF", "SOAP falhou com WS-Security (${e.message}); tentando sem")
            }
        }
        last?.let { return it }
        throw lastError ?: IOException("SOAP sem resposta")
    }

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
            .joinToString("") { String.format(Locale.US, "%02x", it) }

    private companion object {
        const val MOVE_ACTION = "http://www.onvif.org/ver20/ptz/wsdl/ContinuousMove"
        const val STOP_ACTION = "http://www.onvif.org/ver20/ptz/wsdl/Stop"
        const val GET_PROFILES_ACTION = "http://www.onvif.org/ver10/media/wsdl/GetProfiles"
    }
}

// --- Montagem do XML SOAP (funcoes puras para teste em JVM) ---

private const val SOAP_OPEN =
    "<?xml version=\"1.0\" encoding=\"UTF-8\"?>" +
        "<s:Envelope xmlns:s=\"http://www.w3.org/2003/05/soap-envelope\">"

internal fun onvifEnvelope(innerBody: String, securityHeader: String?): String =
    SOAP_OPEN + (securityHeader ?: "") + "<s:Body>" + innerBody + "</s:Body></s:Envelope>"

internal fun onvifSecurityHeader(username: String, password: String): String =
    "<s:Header><wsse:Security " +
        "xmlns:wsse=\"http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd\" " +
        "xmlns:wsu=\"http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd\">" +
        "<wsse:UsernameToken>" +
        "<wsse:Username>${onvifXmlEscape(username)}</wsse:Username>" +
        "<wsse:Password Type=\"http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordText\">" +
        "${onvifXmlEscape(password)}</wsse:Password>" +
        "</wsse:UsernameToken></wsse:Security></s:Header>"

internal fun onvifMoveBody(x: Double, y: Double, zoom: Double, token: String = DEFAULT_TOKEN): String {
    val panTilt = if (x != 0.0 || y != 0.0) {
        String.format(Locale.US, "<tt:PanTilt x=\"%.2f\" y=\"%.2f\"/>", x, y)
    } else ""
    val z = if (zoom != 0.0) String.format(Locale.US, "<tt:Zoom x=\"%.2f\"/>", zoom) else ""
    // Ponto decimal sempre (Locale.US): em pt-BR "%.2f" virava "-0,50" e o
    // parser ONVIF da camera ignorava o comando sem erro.
    return "<tptz:ContinuousMove xmlns:tptz=\"http://www.onvif.org/ver20/ptz/wsdl\" " +
        "xmlns:tt=\"http://www.onvif.org/ver10/schema\">" +
        "<tptz:ProfileToken>$token</tptz:ProfileToken>" +
        "<tptz:Velocity>$panTilt$z</tptz:Velocity>" +
        "<tptz:Timeout>PT1S</tptz:Timeout>" +
        "</tptz:ContinuousMove>"
}

internal fun onvifStopBody(token: String = DEFAULT_TOKEN): String =
    "<tptz:Stop xmlns:tptz=\"http://www.onvif.org/ver20/ptz/wsdl\" xmlns:tt=\"http://www.onvif.org/ver10/schema\">" +
        "<tptz:ProfileToken>$token</tptz:ProfileToken>" +
        "<tptz:PanTilt>true</tptz:PanTilt><tptz:Zoom>true</tptz:Zoom>" +
        "</tptz:Stop>"

internal fun onvifGetProfilesBody(): String =
    "<trt:GetProfiles xmlns:trt=\"http://www.onvif.org/ver10/media/wsdl\" " +
        "xmlns:tt=\"http://www.onvif.org/ver10/schema\"/>"

private const val DEFAULT_TOKEN = "IPCProfilesToken0"

/** Mensagem de SOAP Fault (faultstring/Reason/Text/faultcode), ou null. */
internal fun onvifFaultMessage(body: String, password: String = ""): String? {
    if (body.isBlank()) return null
    val isFault = Regex("<(?:\\w+:)?Fault[\\s>]").containsMatchIn(body)
    if (!isFault) return null
    val text = Regex("<(?:\\w+:)?(?:faultstring|Text|Reason)[^>]*>([^<]+)<", RegexOption.IGNORE_CASE)
        .find(body)?.groupValues?.get(1)?.trim()?.takeIf { it.isNotEmpty() }
        ?: Regex("<(?:\\w+:)?faultcode[^>]*>([^<]+)<", RegexOption.IGNORE_CASE)
            .find(body)?.groupValues?.get(1)?.trim()?.takeIf { it.isNotEmpty() }
        ?: "SOAP Fault"
    return if (password.isNotEmpty()) text.replace(password, "***").take(200) else text.take(200)
}

internal fun onvifXmlEscape(v: String): String =
    v.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        .replace("\"", "&quot;").replace("'", "&apos;")
