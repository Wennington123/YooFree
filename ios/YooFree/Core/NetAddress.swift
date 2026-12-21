import Foundation

/// Endereço da câmera digitado pelo usuário.
///
/// Aceita:
///  - `192.168.1.2` (porta 554, usuário admin)
///  - `192.168.1.2:10554`
///  - `rtsp://admin:senha@192.168.1.2:10554/tcp/av0_0`
///
/// Rejeita texto malformado antes de abrir socket. Porte de
/// `app/src/main/java/br/yoofree/app/net/NetAddress.kt`.
struct NetAddress: Equatable, Sendable {
    let host: String
    let port: Int
    let username: String
    let password: String?
    let path: String?

    init(
        host: String,
        port: Int = 554,
        username: String = "admin",
        password: String? = nil,
        path: String? = nil
    ) {
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.path = path
    }

    var display: String {
        port == 554 ? host : "\(host):\(port)"
    }

    static func parse(_ raw: String) -> NetAddress? {
        let s = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !s.isEmpty, !s.contains(where: { $0.isWhitespace }) else { return nil }

        if s.lowercased().hasPrefix("rtsp://") {
            let pattern = #"^rtsp://(?:([^:@/\s]+)(?::([^@/\s]*))?@)?(\[[^\]\s]+\]|[^:/\s]+)(?::(\d+))?(?:/(\S*))?$"#
            guard let groups = match(pattern, s, caseInsensitive: true) else { return nil }
            let user = nonEmpty(groups[1]) ?? "admin"
            let pass = nonEmpty(groups[2])
            guard let rawHost = groups[3] else { return nil }
            let host = rawHost.trimmingCharacters(in: CharacterSet(charactersIn: "[]"))
            guard validHost(host) else { return nil }
            guard let port = parsePort(groups[4]) else { return nil }
            let rawPath = groups[5] ?? ""
            let path = rawPath.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
            return NetAddress(
                host: host,
                port: port,
                username: user,
                password: pass,
                path: path.isEmpty ? nil : path
            )
        }

        // host[:porta] puro. Não aceita "a:b:c" (dois endereços colados).
        guard s.filter({ $0 == ":" }).count <= 1, !s.contains("/"), !s.contains("@") else { return nil }
        guard let groups = match(#"^([^:/\s@]+)(?::(\d+))?$"#, s) else { return nil }
        guard let host = groups[1], validHost(host) else { return nil }
        guard let port = parsePort(groups[2]) else { return nil }
        return NetAddress(host: host, port: port)
    }

    private static func parsePort(_ raw: String?) -> Int? {
        guard let raw = nonEmpty(raw) else { return 554 }
        guard let port = Int(raw), (1...65535).contains(port) else { return nil }
        return port
    }

    private static func nonEmpty(_ value: String?) -> String? {
        guard let value, !value.isEmpty else { return nil }
        return value
    }

    private static func match(
        _ pattern: String,
        _ string: String,
        caseInsensitive: Bool = false
    ) -> [String?]? {
        let options: NSRegularExpression.Options = caseInsensitive ? [.caseInsensitive] : []
        guard let regex = try? NSRegularExpression(pattern: pattern, options: options) else { return nil }
        let ns = string as NSString
        let full = NSRange(location: 0, length: ns.length)
        guard let result = regex.firstMatch(in: string, options: [], range: full) else { return nil }
        return (0..<result.numberOfRanges).map { index in
            let range = result.range(at: index)
            return range.location == NSNotFound ? nil : ns.substring(with: range)
        }
    }

    private static func validHost(_ host: String) -> Bool {
        if host.isEmpty || host.count > 253 { return false }
        if host.contains(":") { return false } // IPv4/hostname; IPv6 fica para depois

        let parts = host.split(separator: ".", omittingEmptySubsequences: false).map(String.init)
        if !parts.isEmpty && parts.allSatisfy({ !$0.isEmpty && $0.allSatisfy(\.isNumber) }) {
            guard parts.count == 4 else { return false }
            return parts.allSatisfy { part in
                part.count <= 3 && Int(part).map { (0...255).contains($0) } == true
            }
        }

        // Hostname: rótulos alfanuméricos/hífen, sem começar ou terminar com hífen.
        guard host.allSatisfy({ $0.isLetter || $0.isNumber || $0 == "-" || $0 == "." }) else { return false }
        return parts.allSatisfy { label in
            !label.isEmpty && label.count <= 63 && !label.hasPrefix("-") && !label.hasSuffix("-")
        }
    }
}
