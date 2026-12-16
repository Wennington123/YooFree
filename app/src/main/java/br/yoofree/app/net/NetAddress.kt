package br.yoofree.app.net

/**
 * Endereco da camera digitado pelo usuario.
 *
 * Aceita:
 *  - `192.168.1.2`                 (porta 554, usuario admin)
 *  - `192.168.1.2:10554`
 *  - `rtsp://admin:senha@192.168.1.2:10554/tcp/av0_0`
 *
 * Rejeita texto malformado antes de abrir socket (issue TODO 3): antes um
 * campo com dois IPs concatenados entrava no ciclo de reconexao 5 vezes.
 */
data class NetAddress(
    val host: String,
    val port: Int = 554,
    val username: String = "admin",
    val password: String? = null,
    val path: String? = null,
) {
    val display: String
        get() = if (port == 554) host else "$host:$port"

    companion object {
        private val URL_RE = Regex(
            "^rtsp://(?:([^:@/\\s]+)(?::([^@/\\s]*))?@)?(\\[[^\\]\\s]+\\]|[^:/\\s]+)(?::(\\d+))?(?:/(\\S*))?$",
            RegexOption.IGNORE_CASE,
        )
        private val PLAIN_RE = Regex("^([^:/\\s@]+)(?::(\\d+))?$")

        fun parse(raw: String): NetAddress? {
            val s = raw.trim()
            if (s.isEmpty() || s.any { it.isWhitespace() }) return null

            if (s.startsWith("rtsp://", ignoreCase = true)) {
                val m = URL_RE.matchEntire(s) ?: return null
                val user = m.groupValues[1].takeIf { it.isNotEmpty() } ?: "admin"
                val pass = m.groupValues[2].takeIf { it.isNotEmpty() }
                val host = m.groupValues[3].removeSurrounding("[", "]")
                if (!validHost(host)) return null
                val port = m.groupValues[4].takeIf { it.isNotEmpty() }?.toIntOrNull() ?: 554
                if (port !in 1..65535) return null
                val path = m.groupValues[5].trim().trim('/').takeIf { it.isNotEmpty() }
                return NetAddress(host, port, user, pass, path)
            }

            // host[:porta] puro. Nao aceita "a:b:c" (dois enderecos colados).
            if (s.count { it == ':' } > 1 || s.contains('/') || s.contains('@')) return null
            val m = PLAIN_RE.matchEntire(s) ?: return null
            val host = m.groupValues[1]
            if (!validHost(host)) return null
            val port = m.groupValues[2].takeIf { it.isNotEmpty() }?.toIntOrNull() ?: 554
            if (port !in 1..65535) return null
            return NetAddress(host, port)
        }

        private fun validHost(host: String): Boolean {
            if (host.isEmpty() || host.length > 253) return false
            if (host.contains(':')) return false // IPv4/hostname; IPv6 fica para depois
            val ipv4 = host.split('.')
            if (ipv4.all { it.isNotEmpty() && it.all(Char::isDigit) }) {
                if (ipv4.size != 4) return false
                return ipv4.all { part ->
                    part.length <= 3 && part.toIntOrNull()?.let { it in 0..255 } == true
                }
            }
            // Hostname: rotulos alfanumericos/hifen, sem comecar ou terminar com hifen.
            if (!host.all { it.isLetterOrDigit() || it == '-' || it == '.' }) return false
            val labels = host.split('.')
            return labels.all { label ->
                label.isNotEmpty() && label.length <= 63 &&
                    !label.startsWith('-') && !label.endsWith('-')
            }
        }
    }
}
