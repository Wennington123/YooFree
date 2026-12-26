import Foundation
import Darwin

/// Descobre câmeras IP na rede local.
///
/// 1. acha a /24 do próprio aparelho (getifaddrs, sem permissão extra);
/// 2. testa as portas RTSP 554 (Yoosee/GW), 10554 e 10555 (O-KAM/VeePai/QC12);
/// 3. confirma que o host responde RTSP com OPTIONS (evita falso positivo).
final class LanScanner {
    private let onFound: (String) -> Void
    private let onDone: () -> Void
    private let lock = NSLock()
    private var cancelled = false
    private let queue = DispatchQueue(label: "lan-scanner", qos: .userInitiated)
    private static let ports = [554, 10554, 10555]
    private static let connectTimeoutMs: Int32 = 350
    private static let readTimeoutMs: Int32 = 700

    init(onFound: @escaping (String) -> Void, onDone: @escaping () -> Void) {
        self.onFound = onFound
        self.onDone = onDone
    }

    func cancel() {
        lock.lock()
        cancelled = true
        lock.unlock()
    }

    private var isCancelled: Bool {
        lock.lock()
        defer { lock.unlock() }
        return cancelled
    }

    func start() {
        queue.async { [weak self] in
            self?.run()
        }
    }

    private func run() {
        defer { DispatchQueue.main.async { [onDone] in onDone() } }
        let hosts = Self.localHosts()
        if hosts.isEmpty {
            YooLog.shared.add("WARN", "SCAN", "nenhuma rede IPv4 local encontrada")
            return
        }
        let group = DispatchGroup()
        let semaphore = DispatchSemaphore(value: 64)
        let foundLock = NSLock()
        var found: [String] = []
        for host in hosts {
            if isCancelled { break }
            semaphore.wait()
            if isCancelled {
                semaphore.signal()
                break
            }
            group.enter()
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                defer {
                    semaphore.signal()
                    group.leave()
                }
                guard let self, !self.isCancelled else { return }
                for port in Self.ports {
                    if self.isCancelled { return }
                    if Self.looksLikeCamera(host: host, port: port) {
                        let label = port == 554 ? host : "\(host):\(port)"
                        foundLock.lock()
                        let already = found.contains(label)
                        if !already { found.append(label) }
                        foundLock.unlock()
                        if !already {
                            DispatchQueue.main.async { [onFound] in onFound(label) }
                        }
                        break
                    }
                }
            }
        }
        group.wait()
    }

    /// Todos os IPs da(s) /24 local(is), exceto o próprio aparelho.
    private static func localHosts() -> [String] {
        var prefixes = [String]()
        var selfIps = Set<String>()
        var ifaddr: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&ifaddr) == 0, let first = ifaddr else { return [] }
        defer { freeifaddrs(ifaddr) }
        var cursor: UnsafeMutablePointer<ifaddrs>? = first
        while let ptr = cursor {
            defer { cursor = ptr.pointee.ifa_next }
            let flags = Int32(ptr.pointee.ifa_flags)
            let isUp = (flags & IFF_UP) != 0
            let isLoopback = (flags & IFF_LOOPBACK) != 0
            if !isUp || isLoopback { continue }
            guard let addr = ptr.pointee.ifa_addr, addr.pointee.sa_family == UInt8(AF_INET) else { continue }
            var hostBuffer = [CChar](repeating: 0, count: Int(NI_MAXHOST))
            let result = getnameinfo(
                addr,
                socklen_t(addr.pointee.sa_len),
                &hostBuffer,
                socklen_t(hostBuffer.count),
                nil,
                0,
                NI_NUMERICHOST
            )
            if result != 0 { continue }
            let ip = String(cString: hostBuffer)
            let parts = ip.split(separator: ".")
            if parts.count != 4 { continue }
            if ip.hasPrefix("127.") || ip.hasPrefix("169.254.") { continue }
            selfIps.insert(ip)
            let prefix = "\(parts[0]).\(parts[1]).\(parts[2])."
            if !prefixes.contains(prefix) { prefixes.append(prefix) }
        }
        var out: [String] = []
        for prefix in prefixes {
            for last in 1...254 {
                let ip = "\(prefix)\(last)"
                if !selfIps.contains(ip) { out.append(ip) }
            }
        }
        return out
    }

    private static func looksLikeCamera(host: String, port: Int) -> Bool {
        let s = socket(AF_INET, SOCK_STREAM, 0)
        if s < 0 { return false }
        defer { close(s) }
        var one: Int32 = 1
        setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size))
        setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &one, socklen_t(MemoryLayout<Int32>.size))

        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = in_port_t(UInt16(port).bigEndian)
        if inet_pton(AF_INET, host, &addr.sin_addr) != 1 { return false }

        let flags = fcntl(s, F_GETFL, 0)
        _ = fcntl(s, F_SETFL, flags | O_NONBLOCK)
        let rc = withUnsafePointer(to: &addr) { ptr in
            ptr.withMemoryRebound(to: sockaddr.self, capacity: 1) { sockaddrPtr in
                Darwin.connect(s, sockaddrPtr, socklen_t(MemoryLayout<sockaddr_in>.size))
            }
        }
        if rc != 0 {
            if errno != EINPROGRESS { return false }
            var pfd = pollfd(fd: s, events: Int16(POLLOUT), revents: 0)
            if poll(&pfd, 1, connectTimeoutMs) <= 0 { return false }
            var soErr: Int32 = 0
            var len = socklen_t(MemoryLayout<Int32>.size)
            getsockopt(s, SOL_SOCKET, SO_ERROR, &soErr, &len)
            if soErr != 0 { return false }
        }
        _ = fcntl(s, F_SETFL, flags)

        let request = "OPTIONS rtsp://\(host):\(port)/ RTSP/1.0\r\nCSeq: 1\r\nUser-Agent: YooFree\r\n\r\n"
        let requestData = Array(request.utf8)
        let requestCount = requestData.count
        let sent = requestData.withUnsafeBytes { raw in
            Darwin.send(s, raw.baseAddress, requestCount, 0)
        }
        if sent <= 0 { return false }

        var pfd = pollfd(fd: s, events: Int16(POLLIN), revents: 0)
        if poll(&pfd, 1, readTimeoutMs) <= 0 { return false }
        var buffer = [UInt8](repeating: 0, count: 256)
        let n = recv(s, &buffer, buffer.count, 0)
        if n <= 0 { return false }
        let head = String(bytes: buffer[0..<n], encoding: .ascii) ?? ""
        return head.hasPrefix("RTSP/")
    }
}
