import Foundation

/// PTZ ONVIF (SOAP 1.2) para câmeras cujo RTSP SET_PARAMETER responde 200 mas
/// não move (issue #31, firmware 40.01.27). `ContinuousMove` em
/// http://IP:5000/onvif/ptz_service funciona; Stop/GetStatus podem não existir
/// e a câmera costuma fechar a conexão sem resposta.
///
/// Tudo roda numa fila serial própria: a UI nunca espera HTTP. Falha de rede
/// cai no fallback RTSP do CameraSession.
final class OnvifPtz {
    private let host: String
    private let username: String
    private let password: String
    private let port: Int
    private let queue = DispatchQueue(label: "onvif-ptz")
    private let ptzUrl: String
    private let mediaUrl: String
    private var session: URLSession

    private(set) var token = "IPCProfilesToken0"
    private(set) var available = false

    init(host: String, username: String = "admin", password: String = "", port: Int = 5000) {
        self.host = host
        self.username = username
        self.password = password
        self.port = port
        ptzUrl = "http://\(host):\(port)/onvif/ptz_service"
        mediaUrl = "http://\(host):\(port)/onvif/media_service"
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 1.5
        config.timeoutIntervalForResource = 3.0
        config.waitsForConnectivity = false
        session = URLSession(configuration: config)
    }

    func probe(completion: @escaping (Bool) -> Void) {
        queue.async { [weak self] in
            guard let self else { return }
            var ok = false
            var reachable = false
            for url in [self.mediaUrl, self.ptzUrl] {
                guard let r = self.soap(url: url, action: Self.getProfilesAction, body: Self.getProfilesBody) else {
                    continue
                }
                if r.code != nil {
                    reachable = true
                }
                if let code = r.code, (200...299).contains(code) {
                    if let token = Self.firstGroup(#"<(?:\w+:)?ProfileToken>([^<]+)</(?:\w+:)?ProfileToken>"#, in: r.body) {
                        self.token = token.trimmingCharacters(in: .whitespacesAndNewlines)
                    }
                    ok = true
                    break
                }
                if r.connectionLost {
                    reachable = true
                }
            }
            if !ok && reachable { ok = true }
            self.available = ok
            YooLog.shared.add(
                ok ? "INFO" : "WARN", "ONVIF",
                ok ? "PTZ disponível em \(self.ptzUrl) (token=\(self.token))"
                    : "PTZ ONVIF indisponível; usando RTSP"
            )
            DispatchQueue.main.async { completion(ok) }
        }
    }

    func send(_ command: String, onFail: @escaping () -> Void = {}) {
        queue.async { [weak self] in
            guard let self else { return }
            if !self.sendSync(command) {
                DispatchQueue.main.async { onFail() }
            }
        }
    }

    func shutdown() {
        queue.async { [weak self] in
            self?.session.invalidateAndCancel()
        }
    }

    private func sendSync(_ command: String) -> Bool {
        let body: String
        let action: String
        switch command {
        case "LEFT": body = moveBody(-0.5, 0.0, 0.0); action = Self.moveAction
        case "RIGHT": body = moveBody(0.5, 0.0, 0.0); action = Self.moveAction
        case "UP": body = moveBody(0.0, 0.5, 0.0); action = Self.moveAction
        case "DOWN": body = moveBody(0.0, -0.5, 0.0); action = Self.moveAction
        case "ZOOM_IN": body = moveBody(0.0, 0.0, 0.5); action = Self.moveAction
        case "ZOOM_OUT": body = moveBody(0.0, 0.0, -0.5); action = Self.moveAction
        case "STOP", "ZOOM_STOP": body = stopBody(); action = Self.stopAction
        default: return true
        }
        let started = Date()
        guard let r = soap(url: ptzUrl, action: action, body: body) else {
            YooLog.shared.add("WARN", "ONVIF", "PTZ \(command): ONVIF indisponível")
            return false
        }
        if let code = r.code {
            let ms = Int(Date().timeIntervalSince(started) * 1000)
            YooLog.shared.add(
                (200...299).contains(code) ? "INFO" : "WARN", "ONVIF",
                "PTZ \(command) -> HTTP \(code) (\(ms)ms)"
            )
            return (200...299).contains(code)
        }
        if r.timedOut {
            // A câmera às vezes executa o movimento e não responde nada.
            YooLog.shared.add("INFO", "ONVIF", "PTZ \(command) enviado (sem resposta)")
            return true
        }
        if r.connectionLost {
            // Firmware fecha a conexão em vez de devolver fault (issue #31).
            YooLog.shared.add("INFO", "ONVIF", "PTZ \(command): conexão encerrada após envio")
            return true
        }
        YooLog.shared.add("WARN", "ONVIF", "PTZ \(command) falhou: \(r.error ?? "?")")
        return false
    }

    private struct SoapResult {
        let code: Int?
        let body: String
        let timedOut: Bool
        let connectionLost: Bool
        let error: String?
    }

    private func soap(url: String, action: String, body: String) -> SoapResult? {
        guard let parsed = URL(string: url) else { return nil }
        var auth: String?
        for attempt in 1...2 {
            var request = URLRequest(url: parsed)
            request.httpMethod = "POST"
            request.timeoutInterval = 1.5
            request.httpBody = Data(body.utf8)
            request.setValue("application/soap+xml; charset=utf-8; action=\"\(action)\"", forHTTPHeaderField: "Content-Type")
            request.setValue("\"\(action)\"", forHTTPHeaderField: "SOAPAction")
            request.setValue("YooFree", forHTTPHeaderField: "User-Agent")
            if let auth { request.setValue(auth, forHTTPHeaderField: "Authorization") }

            let semaphore = DispatchSemaphore(value: 0)
            var result: SoapResult?
            var challenge: String?
            let task = session.dataTask(with: request) { data, response, error in
                let http = response as? HTTPURLResponse
                let code = http?.statusCode
                let text = data.flatMap { String(data: $0, encoding: .utf8) } ?? ""
                challenge = http?.value(forHTTPHeaderField: "WWW-Authenticate")
                if let error = error as? URLError {
                    switch error.code {
                    case .timedOut:
                        result = SoapResult(code: nil, body: "", timedOut: true, connectionLost: false, error: error.localizedDescription)
                    case .networkConnectionLost:
                        result = SoapResult(code: nil, body: "", timedOut: false, connectionLost: true, error: error.localizedDescription)
                    default:
                        result = SoapResult(code: nil, body: "", timedOut: false, connectionLost: false, error: error.localizedDescription)
                    }
                } else if let error {
                    result = SoapResult(code: nil, body: "", timedOut: false, connectionLost: false, error: error.localizedDescription)
                } else {
                    result = SoapResult(code: code, body: text, timedOut: false, connectionLost: false, error: nil)
                }
                semaphore.signal()
            }
            task.resume()
            _ = semaphore.wait(timeout: .now() + 5.0)

            guard let result else {
                task.cancel()
                return SoapResult(code: nil, body: "", timedOut: true, connectionLost: false, error: "timeout")
            }
            if result.code == 401 && attempt == 1 && !password.isEmpty, let challenge {
                auth = buildAuth(challenge: challenge, url: parsed)
                if auth != nil { continue }
            }
            return result
        }
        return nil
    }

    private func buildAuth(challenge: String, url: URL) -> String? {
        if challenge.lowercased().hasPrefix("basic") {
            return DigestAuth.basicHeader(username: username, password: password)
        }
        if !challenge.lowercased().hasPrefix("digest") { return nil }
        let path = url.path.isEmpty ? "/" : url.path
        return DigestAuth.digestHeader(
            challenge: challenge,
            method: "POST",
            uri: path,
            username: username,
            password: password,
            nc: 1,
            cnonce: "yoofree1"
        )
    }

    private func moveBody(_ x: Double, _ y: Double, _ zoom: Double) -> String {
        let panTilt = (x != 0.0 || y != 0.0)
            ? String(format: "<tt:PanTilt x=\"%.2f\" y=\"%.2f\"/>", x, y) : ""
        let z = zoom != 0.0 ? String(format: "<tt:Zoom x=\"%.2f\"/>", zoom) : ""
        return Self.soapHead
            + "<tptz:ContinuousMove xmlns:tptz=\"http://www.onvif.org/ver20/ptz/wsdl\" xmlns:tt=\"http://www.onvif.org/ver10/schema\">"
            + "<tptz:ProfileToken>\(token)</tptz:ProfileToken>"
            + "<tptz:Velocity>\(panTilt)\(z)</tptz:Velocity>"
            + "</tptz:ContinuousMove>" + Self.soapTail
    }

    private func stopBody() -> String {
        Self.soapHead
            + "<tptz:Stop xmlns:tptz=\"http://www.onvif.org/ver20/ptz/wsdl\" xmlns:tt=\"http://www.onvif.org/ver10/schema\">"
            + "<tptz:ProfileToken>\(token)</tptz:ProfileToken>"
            + "<tptz:PanTilt>true</tptz:PanTilt><tptz:Zoom>true</tptz:Zoom>"
            + "</tptz:Stop>" + Self.soapTail
    }

    private static func firstGroup(_ pattern: String, in string: String) -> String? {
        guard let regex = try? NSRegularExpression(pattern: pattern),
              let result = regex.firstMatch(in: string, options: [], range: NSRange(location: 0, length: (string as NSString).length)),
              result.range(at: 1).location != NSNotFound else { return nil }
        return (string as NSString).substring(with: result.range(at: 1))
    }

    private static let moveAction = "http://www.onvif.org/ver20/ptz/wsdl/ContinuousMove"
    private static let stopAction = "http://www.onvif.org/ver20/ptz/wsdl/Stop"
    private static let getProfilesAction = "http://www.onvif.org/ver10/media/wsdl/GetProfiles"
    private static let soapHead = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
        + "<s:Envelope xmlns:s=\"http://www.w3.org/2003/05/soap-envelope\"><s:Body>"
    private static let soapTail = "</s:Body></s:Envelope>"
    private static let getProfilesBody = soapHead
        + "<trt:GetProfiles xmlns:trt=\"http://www.onvif.org/ver10/media/wsdl\" xmlns:tt=\"http://www.onvif.org/ver10/schema\"/>"
        + soapTail
}
