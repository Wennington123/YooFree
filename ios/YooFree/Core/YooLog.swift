import Foundation

/// Log de eventos em memória para o relatório de diagnóstico.
final class YooLog {
    static let shared = YooLog()

    private let lock = NSLock()
    private var lines: [String] = []
    private let maxLines = 600
    private let formatter: DateFormatter

    private init() {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "HH:mm:ss.SSS"
        formatter = f
    }

    func add(_ level: String, _ tag: String, _ message: String) {
        let line = "[\(formatter.string(from: Date()))] \(level) \(tag) \(message)"
        lock.lock()
        lines.append(line)
        if lines.count > maxLines {
            lines.removeFirst(lines.count - maxLines)
        }
        lock.unlock()
    }

    func snapshot() -> String {
        lock.lock()
        defer { lock.unlock() }
        return lines.joined(separator: "\n")
    }

    func clear() {
        lock.lock()
        lines.removeAll()
        lock.unlock()
    }
}
