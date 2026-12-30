package br.yoofree.app.net

import java.net.InetSocketAddress
import java.net.Socket

/**
 * Checa se a camera responde RTSP (OPTIONS).
 *
 * Usa o socket normal do aparelho, entao funciona na rede local e tambem por
 * rotas VPN (ex.: Tailscale) — e o que permite "Verificar" cameras salvas
 * estando fora de casa.
 */
object CameraProbe {
    private const val CONNECT_TIMEOUT_MS = 3000
    private const val READ_TIMEOUT_MS = 1500

    fun isReachable(addr: NetAddress): Boolean =
        isReachable(addr, CONNECT_TIMEOUT_MS, READ_TIMEOUT_MS)

    fun isReachable(
        addr: NetAddress,
        connectTimeoutMs: Int,
        readTimeoutMs: Int = READ_TIMEOUT_MS,
    ): Boolean {
        val socket = Socket()
        return try {
            socket.tcpNoDelay = true
            socket.connect(InetSocketAddress(addr.host, addr.port), connectTimeoutMs)
            socket.soTimeout = readTimeoutMs
            val out = socket.getOutputStream()
            val request = "OPTIONS rtsp://${addr.host}:${addr.port}/ RTSP/1.0\r\n" +
                "CSeq: 1\r\n" +
                "User-Agent: YooFree\r\n\r\n"
            out.write(request.toByteArray(Charsets.US_ASCII))
            out.flush()
            val buf = ByteArray(256)
            val n = socket.getInputStream().read(buf)
            n > 0 && String(buf, 0, n, Charsets.US_ASCII).startsWith("RTSP/")
        } catch (_: Throwable) {
            false
        } finally {
            runCatching { socket.close() }
        }
    }
}
