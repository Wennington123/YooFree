import Foundation
import Darwin

protocol RtspClientListener: AnyObject {
    func rtspOnConnected()
    func rtspOnAccessUnit(_ nals: [Data], ptsUs: Int64)
    func rtspOnError(_ message: String, authRequired: Bool)
    func rtspOnDisconnected()
    func rtspOnStreamLost()
    func rtspOnRetryIn(delayMs: Int64, attempt: Int, max: Int)
    func rtspOnGaveUp()
    func rtspOnAudio(_ payload: Data, payloadType: Int, rtpTimestamp: UInt32)
    func rtspOnVideoCodec(avc: Bool, sps: Data?, pps: Data?, vps: Data?, guessed: Bool, source: String)
    func rtspOnPtzResult(code: Int, command: String)
}

extension RtspClientListener {
    func rtspOnStreamLost() {}
    func rtspOnRetryIn(delayMs: Int64, attempt: Int, max: Int) {}
    func rtspOnGaveUp() {}
    func rtspOnAudio(_ payload: Data, payloadType: Int, rtpTimestamp: UInt32) {}
    func rtspOnVideoCodec(avc: Bool, sps: Data?, pps: Data?, vps: Data?, guessed: Bool, source: String) {}
    func rtspOnPtzResult(code: Int, command: String) {}
}

enum RtspError: Error {
    case authRequired
    case socket(String)
    case failed(String)

    var message: String {
        switch self {
        case .authRequired: return "RTSP password required"
        case .socket(let m): return m
        case .failed(let m): return m
        }
    }
}

/// Cliente RTSP mínimo, feito sob medida para câmeras Yoosee/GW.
///
/// Essas câmeras NÃO falam RTSP padrão: o DESCRIBE responde 400 quando o cliente
/// manda Authorization Basic, então players prontos não conseguem ler o SDP. Mas
/// SETUP + PLAY funcionam sem autenticação (ou com HTTP Digest, suportado aqui).
/// Porte direto de `app/src/main/java/br/yoofree/app/rtsp/RtspClient.kt`.
final class RtspClient {
    private static let tag = "YooFree-RTSP"
    private static let ua = "LibVLC/2.2.6 (LIVE555 Streaming Media v2016.02.22)"
    private static let rtpClock: Int64 = 90_000
    private static let ptPcmu = 0
    private static let ptPcma = 8

    static let maxAttempts = 5
    private static let retryStepMs: Int64 = 2_000
    private static let maxRetryDelayMs: Int64 = 10_000
    private static let stableSessionMs: Int64 = 30_000
    private static let maxPendingVideo = 48
    private static let stallTimeoutMs: Int64 = 25_000
    private static let noAuTimeoutMs: Int64 = 10_000
    private static let keepAliveMs: Int64 = 10_000
    private static let guessTimeoutMs: Int64 = 9_000

    /// Perfil O-KAM/VeePai/QC12: portas 10554/10555, caminhos av0_*.
    private static let okamPaths = [
        "/tcp/av0_0",
        "/udp/av0_0",
        "/tcp/av0_1",
        "/udp/av0_1",
        "/TCP/av0_0",
        "/UDP/av0_0",
    ]

    /// Caminhos RTSP usados por firmwares Yoosee/GW e por clones ONVIF.
    private static let candidatePaths = [
        "/onvif1/track1",
        "/onvif1",
        "/track1",
        "/live/ch0",
        "/videoMain",
        "/media/video1",
        "/h264/ch1/main/av_stream",
        "/cam/realmonitor?channel=1&subtype=0",
        "/Streaming/Channels/101",
        "/11",
        "/12",
    ]

    private let host: String
    private let port: Int
    private let path: String
    private let password: String
    private let username: String
    private weak var listener: RtspClientListener?

    private let stateLock = NSLock()
    private let sockLock = NSLock()
    private let writeLock = NSLock()
    private let retryCond = NSCondition()
    private let ptzCond = NSCondition()
    private let ptzByCseqLock = NSLock()

    private var running = false
    private var retryAllowed = true
    private var fd: Int32 = -1

    private var session = ""
    private var cseq = 0
    private var lastRequestCseq = -1
    private var lastKeepAliveCseq = -1
    private var ptzByCseq: [Int: String] = [:]
    private var ptzQueue: [String] = []
    private var keepAliveOkLogged = false

    private var depacketizer: VideoDepacketizer = HevcDepacketizer()
    private var sdpSps: Data?
    private var sdpPps: Data?
    private var sdpVps: Data?
    private var pendingVideo: [(payload: Data, marker: Bool, ts: UInt32)] = []
    private var codecLocked = false
    private var videoProbe = CodecProbe()
    private var firstPacketLogged = false
    private var firstTs: Int64 = -1
    private var auCount = 0
    private var firstAuLogged = false
    private var sdpCodec: CodecProbe.Codec?
    private var sdpVideoPts = Set<Int>()
    private var sdpAudioPts = Set<Int>()
    private var codecIsAvc = false
    private var codecGuessed = false
    private var frameDecoded = false
    private var codecLockedAt: Int64 = 0
    private var lastVideoTarget = ""
    private var sessionUrl = ""
    private var lastAuMs: Int64 = 0
    private var lastVideoPacketMs: Int64 = 0
    private var firstVideoPacketMs: Int64 = 0
    private var noAuWarned = false

    private let transports = [
        "RTP/AVP/TCP;unicast;interleaved=0-1",
        "RTP/AVP/TCP;unicast;interleaved=0-1;mode=\"PLAY\"",
    ]

    // Auth Digest (RFC 2617): aprendida no primeiro 401 e reusada nas próximas
    // requisições. Sem senha configurada, nada é enviado.
    private var authHeader: String?
    private var authChallenge: String?
    private var authNc = 0
    private let cnonce = DigestAuth.randomCnonce()
    private var keepAliveWithOptions = false

    private var videoChannel = 0
    private var audioChannel = 2

    private var cleanPath: String {
        let trimmed = path.trimmingCharacters(in: .whitespacesAndNewlines)
        let stripped = trimmed.drop(while: { $0 == "/" })
        return stripped.isEmpty ? "onvif1" : String(stripped)
    }

    private var baseUrl: String {
        port == 554 ? "rtsp://\(host)/\(cleanPath)" : "rtsp://\(host):\(port)/\(cleanPath)"
    }

    init(
        host: String,
        port: Int = 554,
        path: String = "onvif1",
        password: String = "",
        username: String = "admin",
        listener: RtspClientListener
    ) {
        self.host = host
        self.port = port
        self.path = path
        self.password = password
        self.username = username
        self.listener = listener
    }

    private func nowMs() -> Int64 {
        Int64(ProcessInfo.processInfo.systemUptime * 1000)
    }

    private func isRunning() -> Bool {
        stateLock.lock()
        let value = running
        stateLock.unlock()
        return value
    }

    /// Chamado pelo CameraSession quando o decoder produz o primeiro quadro.
    func markFrameDecoded() {
        frameDecoded = true
    }

    func start() {
        if isRunning() { return }
        stateLock.lock()
        running = true
        stateLock.unlock()
        let ptzThread = Thread { [weak self] in self?.ptzLoop() }
        ptzThread.name = "rtsp-ptz"
        ptzThread.start()
        let clientThread = Thread { [weak self] in self?.runLoop() }
        clientThread.name = "rtsp-client"
        clientThread.start()
    }

    func stop() {
        stateLock.lock()
        running = false
        stateLock.unlock()
        retryCond.lock()
        retryCond.broadcast()
        retryCond.unlock()
        ptzCond.lock()
        ptzCond.broadcast()
        ptzCond.unlock()
        dropSocket()
    }

    /// App em segundo plano: segura as tentativas de reconexão.
    func setRetryAllowed(_ allowed: Bool) {
        stateLock.lock()
        retryAllowed = allowed
        stateLock.unlock()
        if allowed {
            retryCond.lock()
            retryCond.broadcast()
            retryCond.unlock()
        }
    }

    // MARK: - Loop de vida

    private func runLoop() {
        var attempt = 0
        while isRunning() {
            let startedAt = nowMs()
            do {
                try connectAndStream()
                if !isRunning() { break }
                YooLog.shared.add("WARN", "RTSP", "stream caiu")
                listener?.rtspOnStreamLost()
            } catch RtspError.authRequired {
                YooLog.shared.add("ERROR", "RTSP", "camera exige senha RTSP (Digest)")
                listener?.rtspOnError("RTSP password required", authRequired: true)
                break
            } catch {
                if !isRunning() {
                    YooLog.shared.add("INFO", "SES", "sessão encerrada pelo app")
                    break
                }
                let message = (error as? RtspError)?.message ?? error.localizedDescription
                YooLog.shared.add("ERROR", "RTSP", "erro: \(message)")
                listener?.rtspOnError(message, authRequired: false)
            }
            teardown()

            if !isRunning() { break }
            if nowMs() - startedAt > Self.stableSessionMs { attempt = 0 }
            attempt += 1
            if attempt > Self.maxAttempts {
                YooLog.shared.add("WARN", "RTSP", "desisti após \(Self.maxAttempts) tentativas")
                listener?.rtspOnGaveUp()
                break
            }
            let delay = min(Self.retryStepMs * Int64(attempt), Self.maxRetryDelayMs)
            YooLog.shared.add("INFO", "RTSP", "reconectando em \(delay / 1000)s (\(attempt)/\(Self.maxAttempts))")
            listener?.rtspOnRetryIn(delayMs: delay, attempt: attempt, max: Self.maxAttempts)
            if !waitBeforeRetry(delayMs: delay) { break }
        }
        stateLock.lock()
        running = false
        stateLock.unlock()
        session = ""
        listener?.rtspOnDisconnected()
    }

    private func waitBeforeRetry(delayMs: Int64) -> Bool {
        let end = nowMs() + delayMs
        retryCond.lock()
        while isRunning() {
            stateLock.lock()
            let allowed = retryAllowed
            stateLock.unlock()
            if !allowed {
                retryCond.wait(until: Date(timeIntervalSinceNow: 0.5))
                continue
            }
            let left = end - nowMs()
            if left <= 0 { break }
            retryCond.wait(until: Date(timeIntervalSinceNow: min(Double(left) / 1000.0, 0.25)))
        }
        retryCond.unlock()
        if !isRunning() {
            YooLog.shared.add("INFO", "SES", "reconexão cancelada pelo app")
        }
        return isRunning()
    }

    private func teardown() {
        let url = sessionUrl.isEmpty ? baseUrl : sessionUrl
        _ = try? request("TEARDOWN \(url) RTSP/1.0", headers: [], readResponse: false)
        dropSocket()
        session = ""
    }

    // MARK: - Sessão

    private func connectAndStream() throws {
        session = ""
        sdpSps = nil
        sdpPps = nil
        sdpVps = nil
        sdpCodec = nil
        sdpVideoPts = []
        sdpAudioPts = []
        keepAliveWithOptions = false
        sessionUrl = baseUrl
        try connect()

        // 1) SETUP direto, SEM DESCRIBE: em firmwares Yoosee/GW (HIipCamera) o
        //    DESCRIBE cobra auth e envenena a conexão. OPTIONS -> SETUP -> PLAY
        //    sem auth funciona: o vídeo vem em /track1 e o áudio em /track2.
        var videoUrl: String?
        var audioUrl: String?
        let okamFirst = (port == 10554 || port == 10555) ? Self.okamPaths.map { urlFor($0) } : []
        let directTargets = unique(okamFirst + ["\(baseUrl)/track1", baseUrl, urlFor("/media/video1")])
        var (setupCode, setupResponse) = try runSetup(directTargets)

        if setupCode != 200 {
            // 2) Plano B: DESCRIBE em conexão NOVA.
            YooLog.shared.add("INFO", "RTSP", "SETUP direto recusado (\(setupCode)); tentando DESCRIBE")
            dropSocket()
            try connect()
            do {
                let (code, sdp) = try describe(baseUrl)
                YooLog.shared.add("INFO", "RTSP", "DESCRIBE -> \(code)")
                if code == 200 && !sdp.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    let info = applySdp(sdp, base: baseUrl)
                    videoUrl = info.videoUrl
                    audioUrl = info.audioUrl
                    YooLog.shared.add("INFO", "RTSP", "SDP video=\(videoUrl ?? "-") audio=\(audioUrl ?? "-")")
                } else if (code == 401 || code == 403) && password.isEmpty {
                    throw RtspError.authRequired
                }
            } catch let error as RtspError {
                if case .authRequired = error { throw error }
                YooLog.shared.add("INFO", "RTSP", "DESCRIBE indisponível: \(error.message)")
            }
            let sdpTargets = unique([videoUrl].compactMap { $0 } + directTargets)
            dropSocket()
            try connect()
            (setupCode, setupResponse) = try runSetup(sdpTargets)
        }

        // 3) Último recurso: vários firmwares só aceitam SETUP em um caminho
        //    específico e derrubam o socket nos outros. Cada caminho ganha uma
        //    conexão nova.
        if setupCode != 200 {
            let ordered = (port == 10554 || port == 10555)
                ? Self.okamPaths + Self.candidatePaths
                : Self.candidatePaths + Self.okamPaths
            let extraTargets = unique(
                ordered.map { urlFor($0) }.filter {
                    $0 != baseUrl && $0 != "\(baseUrl)/track1" && $0 != urlFor("/media/video1")
                }
            )
            YooLog.shared.add("INFO", "RTSP", "procurando trilha em \(extraTargets.count) caminhos")
            let scan = try scanTargets(extraTargets)
            setupCode = scan.code
            setupResponse = scan.response
            videoUrl = scan.video ?? videoUrl
            audioUrl = scan.audio ?? audioUrl
        }
        if setupCode != 200 { throw fail("SETUP", setupResponse) }

        session = firstGroup(#"Session:\s*([0-9a-zA-Z]+)"#, in: setupResponse, caseInsensitive: true) ?? ""
        let videoTarget = lastVideoTarget

        // 4) Áudio: trilha do SDP quando anunciada; sem SDP nenhum, chuta
        //    /track2 (a HIipCamera aceita: 200). Se o SETUP do áudio fechar a
        //    conexão, reconecta e refaz só o vídeo.
        let audioTargets: [String]
        if let audioUrl {
            audioTargets = [audioUrl]
        } else if videoUrl == nil {
            audioTargets = ["\(sessionUrl.isEmpty ? baseUrl : sessionUrl)/track2"]
        } else {
            audioTargets = []
        }
        for target in audioTargets {
            guard let audioResp = try? request(
                "SETUP \(target) RTSP/1.0",
                headers: ["Transport: RTP/AVP/TCP;unicast;interleaved=2-3", "User-Agent: \(Self.ua)"]
            ) else { continue }
            if statusCode(audioResp) == 200 {
                if let (rtp, _) = interleaved(audioResp) { audioChannel = rtp }
                break
            }
            if audioResp.isEmpty {
                try reconnect("após o audio fechar a conexão")
                let (code, resp) = try runSetup([videoTarget])
                if code != 200 { throw fail("SETUP", resp) }
                session = firstGroup(#"Session:\s*([0-9a-zA-Z]+)"#, in: resp, caseInsensitive: true) ?? ""
                break
            }
        }

        // A câmera pode não devolver resposta textual ao PLAY e começar a mandar
        // frames na hora. Não exigimos a resposta: o streamLoop trata os dois casos.
        _ = try request("PLAY \(sessionUrl) RTSP/1.0", headers: ["User-Agent: \(Self.ua)"], readResponse: false)

        // Cada tentativa é uma sessão nova: o probe recomeça a votação.
        videoProbe = CodecProbe()
        pendingVideo.removeAll()
        codecLocked = false
        codecGuessed = false
        frameDecoded = false
        codecLockedAt = 0
        firstPacketLogged = false
        firstAuLogged = false
        firstTs = -1
        auCount = 0
        lastAuMs = nowMs()
        firstVideoPacketMs = 0
        lastVideoPacketMs = 0
        noAuWarned = false
        keepAliveOkLogged = false
        ptzByCseqLock.lock()
        ptzByCseq.removeAll()
        ptzByCseqLock.unlock()
        listener?.rtspOnConnected()
        YooLog.shared.add("INFO", "RTSP", "conectado (SETUP OK, PLAY enviado)")
        try streamLoop()
    }

    private func unique(_ values: [String]) -> [String] {
        var seen = Set<String>()
        var out: [String] = []
        for value in values where !seen.contains(value) {
            seen.insert(value)
            out.append(value)
        }
        return out
    }

    private func urlFor(_ path: String) -> String {
        port == 554 ? "rtsp://\(host)\(path)" : "rtsp://\(host):\(port)\(path)"
    }

    private func dropSocket() {
        sockLock.lock()
        let s = fd
        fd = -1
        sockLock.unlock()
        if s >= 0 {
            shutdown(s, SHUT_RDWR)
            close(s)
        }
    }

    private func currentFd() -> Int32 {
        sockLock.lock()
        let s = fd
        sockLock.unlock()
        return s
    }

    private func connect() throws {
        var hints = addrinfo()
        hints.ai_family = AF_UNSPEC
        hints.ai_socktype = SOCK_STREAM
        var res: UnsafeMutablePointer<addrinfo>?
        let gai = getaddrinfo(host, String(port), &hints, &res)
        guard gai == 0, let first = res else {
            throw RtspError.socket("connect failed: getaddrinfo \(gai)")
        }
        defer { freeaddrinfo(res) }
        var lastErrno: Int32 = ECONNREFUSED
        var cursor: UnsafeMutablePointer<addrinfo>? = first
        while let ai = cursor {
            let s = socket(ai.pointee.ai_family, ai.pointee.ai_socktype, ai.pointee.ai_protocol)
            if s >= 0 {
                var one: Int32 = 1
                setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size))
                setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &one, socklen_t(MemoryLayout<Int32>.size))
                let flags = fcntl(s, F_GETFL, 0)
                _ = fcntl(s, F_SETFL, flags | O_NONBLOCK)
                let rc = Darwin.connect(s, ai.pointee.ai_addr, ai.pointee.ai_addrlen)
                var connected = rc == 0
                if !connected && errno == EINPROGRESS {
                    var pfd = pollfd(fd: s, events: Int16(POLLOUT), revents: 0)
                    let pr = poll(&pfd, 1, 5000)
                    if pr > 0 {
                        var soErr: Int32 = 0
                        var len = socklen_t(MemoryLayout<Int32>.size)
                        getsockopt(s, SOL_SOCKET, SO_ERROR, &soErr, &len)
                        if soErr == 0 {
                            connected = true
                        } else {
                            lastErrno = soErr
                        }
                    } else {
                        lastErrno = ETIMEDOUT
                    }
                } else if !connected {
                    lastErrno = errno
                }
                if connected {
                    _ = fcntl(s, F_SETFL, flags)
                    sockLock.lock()
                    fd = s
                    sockLock.unlock()
                    setReadTimeout(5.0)
                    return
                }
                close(s)
            }
            cursor = ai.pointee.ai_next
        }
        throw RtspError.socket("connect failed: \(String(cString: strerror(lastErrno)))")
    }

    private func setReadTimeout(_ seconds: Double) {
        let s = currentFd()
        if s < 0 { return }
        var tv = timeval(
            tv_sec: Int(seconds),
            tv_usec: Int32((seconds - floor(seconds)) * 1_000_000)
        )
        setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
    }

    private func reconnect(_ reason: String) throws {
        YooLog.shared.add("INFO", "RTSP", "reconectando (\(reason))")
        dropSocket()
        session = ""
        try connect()
    }

    private func ensureConnected() throws {
        if currentFd() < 0 {
            session = ""
            try connect()
        }
    }

    private struct ScanResult {
        let code: Int
        let response: String
        let video: String?
        let audio: String?
    }

    /// Tenta SETUP em alvos x transportes; devolve (código, resposta bruta).
    private func runSetup(_ targets: [String]) throws -> (Int, String) {
        var code = -1
        var resp = ""
        var closedCount = 0
        var authSeen = false
        var authResponse = ""
        targetLoop: for target in targets {
            for transport in transports {
                try ensureConnected()
                let r: String
                do {
                    r = try request(
                        "SETUP \(target) RTSP/1.0",
                        headers: ["Transport: \(transport)", "User-Agent: \(Self.ua)"]
                    )
                } catch {
                    closedCount += 1
                    YooLog.shared.add("WARN", "RTSP", "SETUP \(target): camera fechou a conexão")
                    dropSocket()
                    continue targetLoop
                }
                resp = r
                code = statusCode(r)
                if code == 200 {
                    if let (rtp, _) = interleaved(r) { videoChannel = rtp }
                    lastVideoTarget = target
                    sessionUrl = aggregateUrl(target)
                    break targetLoop
                }
                if code == 401 || code == 403 {
                    authSeen = true
                    authResponse = r
                    if authHeader == nil && authChallenge == nil { dropSocket() }
                    continue targetLoop
                }
                if code == -1 {
                    closedCount += 1
                    YooLog.shared.add("WARN", "RTSP", "SETUP \(target): sem resposta, conexão fechada")
                    dropSocket()
                    break
                }
                if !(400...499).contains(code) { throw fail("SETUP \(target)", r) }
            }
        }
        if closedCount > 0 {
            YooLog.shared.add("WARN", "RTSP", "camera fechou a conexão em \(closedCount) tentativa(s) de SETUP")
        }
        if authSeen {
            if password.isEmpty { throw RtspError.authRequired }
            throw fail("SETUP", authResponse)
        }
        return (code, resp)
    }

    private func fail(_ stage: String, _ response: String) -> RtspError {
        let first = response.components(separatedBy: .newlines).first?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let code = statusCode(response)
        let hasAuth = authHeader != nil || authChallenge != nil
        let hint: String
        if first.isEmpty {
            if hasAuth {
                hint = " (the camera closed the connection; is the password correct?)"
            } else if password.isEmpty {
                hint = " (the camera closed the connection without answering; if it has a password, fill in the password field)"
            } else {
                hint = " (the camera closed the connection without answering)"
            }
        } else if code == 401 || code == 403 {
            hint = hasAuth ? " (wrong password?)" : " (the camera requires a password over RTSP)"
        } else if code == 404 {
            hint = " (this SETUP URI does not exist in the firmware)"
        } else if code == 405 {
            hint = " (firmware does not accept SETUP on this URI)"
        } else if code == 501 {
            hint = " (firmware does not implement SETUP)"
        } else if code == 400 && hasAuth {
            hint = " (wrong password?)"
        } else {
            hint = ""
        }
        return RtspError.failed("\(stage) failed: \(first)\(hint)")
    }

    private func statusCode(_ response: String) -> Int {
        firstGroup(#"RTSP/\d\.\d (\d{3})"#, in: response).flatMap(Int.init) ?? -1
    }

    private func responseHeader(_ response: String, _ name: String) -> String? {
        let escaped = NSRegularExpression.escapedPattern(for: name)
        return firstGroup("(?im)^\(escaped):\\s*(.+)$", in: response)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private func interleaved(_ response: String) -> (Int, Int)? {
        guard let transport = responseHeader(response, "Transport"),
              let m = firstGroup(#"interleaved=(\d+)(?:-(\d+))?"#, in: transport),
              let rtp = Int(m) else { return nil }
        let rtcp = firstGroup(#"interleaved=\d+-(\d+)"#, in: transport).flatMap(Int.init) ?? (rtp + 1)
        return (rtp, rtcp)
    }

    /// Varredura de caminhos no último recurso: para cada URI faz DESCRIBE e
    /// SETUP em conexão nova, porque o próprio DESCRIBE envenena alguns firmwares.
    private func scanTargets(_ targets: [String]) throws -> ScanResult {
        var lastCode = -1
        var lastResp = ""
        for target in targets {
            dropSocket()
            try connect()
            var video: String?
            var audio: String?
            do {
                let (code, sdp) = try describe(target)
                YooLog.shared.add("INFO", "RTSP", "DESCRIBE \(target) -> \(code)")
                if code == 200 && !sdp.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    let info = applySdp(sdp, base: target)
                    video = info.videoUrl
                    audio = info.audioUrl
                    YooLog.shared.add("INFO", "RTSP", "SDP \(target): video=\(video ?? "-") audio=\(audio ?? "-")")
                } else if (code == 401 || code == 403) && password.isEmpty {
                    throw RtspError.authRequired
                }
            } catch let error as RtspError {
                if case .authRequired = error { throw error }
            } catch {
                // DESCRIBE indisponível: segue para o SETUP.
            }
            dropSocket()
            try connect()
            let setupTargets = unique([video].compactMap { $0 } + [target])
            let (code, resp) = try runSetup(setupTargets)
            lastCode = code
            lastResp = resp
            if code == 200 { return ScanResult(code: code, response: resp, video: video, audio: audio) }
        }
        return ScanResult(code: lastCode, response: lastResp, video: nil, audio: nil)
    }

    private func describe(_ url: String) throws -> (Int, String) {
        let head = try request(
            "DESCRIBE \(url) RTSP/1.0",
            headers: ["Accept: application/sdp", "User-Agent: \(Self.ua)"]
        )
        let code = statusCode(head)
        if code != 200 { return (code, "") }
        let length = responseHeader(head, "Content-Length").flatMap(Int.init) ?? 0
        return (code, try readExactly(length))
    }

    private func readExactly(_ count: Int) throws -> String {
        if count <= 0 { return "" }
        let s = currentFd()
        if s < 0 { return "" }
        var buf = [UInt8](repeating: 0, count: count)
        var read = 0
        while read < count {
            let r = buf.withUnsafeMutableBytes { raw -> Int in
                guard let base = raw.baseAddress else { return -1 }
                return recv(s, base.advanced(by: read), count - read, 0)
            }
            if r <= 0 { break }
            read += r
        }
        return String(bytes: buf[0..<read], encoding: .ascii) ?? ""
    }

    @discardableResult
    private func applySdp(_ sdp: String, base: String) -> SdpInfo {
        let info = SdpParser.parse(sdp: sdp, base: base, host: host, port: port)
        sdpSps = info.sps
        sdpPps = info.pps
        sdpVps = info.vps
        sdpVideoPts = info.videoPts
        sdpAudioPts = info.audioPts
        switch info.videoCodec {
        case "AVC": sdpCodec = .avc
        case "HEVC": sdpCodec = .hevc
        default: sdpCodec = nil
        }
        let csd = (info.sps != nil && info.pps != nil) ? "SDP CSD presente" : "sem CSD no SDP"
        YooLog.shared.add(
            "INFO", "RTSP",
            "SDP: codec=\(info.videoCodec ?? "?") videoPt=\(info.videoPts.isEmpty ? "-1" : info.videoPts.sorted().map(String.init).joined(separator: ","))" +
                " audioPt=\(info.audioPts.sorted().map(String.init).joined(separator: ",")) \(csd)"
        )
        return info
    }

    /// Remove o sufixo da trilha para obter a URL agregada da sessão.
    private func aggregateUrl(_ target: String) -> String {
        var result = target
        if let range = result.range(of: #"/trackID=\d+$"#, options: .regularExpression) {
            result.removeSubrange(range)
        }
        if let range = result.range(of: #"/track\d+$"#, options: .regularExpression) {
            result.removeSubrange(range)
        }
        return result
    }

    // MARK: - Requisições

    private func request(
        _ line: String,
        headers: [String],
        readResponse: Bool = true,
        ptzTag: String? = nil
    ) throws -> String {
        let first = try send(line, headers: headers, readResponse: readResponse, ptzTag: ptzTag)
        if !readResponse { return "" }
        if statusCode(first) == 401 && !password.isEmpty {
            let challenge = responseHeader(first, "WWW-Authenticate")?.trimmingCharacters(in: .whitespacesAndNewlines)
            if let challenge, challenge.lowercased().hasPrefix("digest") {
                let parts = line.split(separator: " ").map(String.init)
                let method = parts.first ?? ""
                let uri = parts.count > 1 ? parts[1] : ""
                authNc += 1
                if let header = DigestAuth.digestHeader(
                    challenge: challenge,
                    method: method,
                    uri: uri,
                    username: username,
                    password: password,
                    nc: authNc,
                    cnonce: cnonce
                ) {
                    authChallenge = challenge
                    return try send(line, headers: headers)
                }
                YooLog.shared.add("WARN", "RTSP", "desafio Digest não suportado: \(challenge)")
            }
            if let challenge, challenge.lowercased().hasPrefix("basic") {
                authHeader = DigestAuth.basicHeader(username: username, password: password)
                YooLog.shared.add("INFO", "RTSP", "autenticação Basic")
                return try send(line, headers: headers)
            }
        }
        return first
    }

    private func send(
        _ line: String,
        headers: [String],
        readResponse: Bool = true,
        ptzTag: String? = nil
    ) throws -> String {
        writeLock.lock()
        defer { writeLock.unlock() }
        cseq += 1
        lastRequestCseq = cseq
        if let ptzTag, line.hasPrefix("SET_PARAMETER") {
            ptzByCseqLock.lock()
            ptzByCseq[cseq] = ptzTag
            while ptzByCseq.count > 12, let firstKey = ptzByCseq.keys.sorted().first {
                ptzByCseq.removeValue(forKey: firstKey)
            }
            ptzByCseqLock.unlock()
            YooLog.shared.add("INFO", "PTZ", "enviado: \(ptzTag) (CSeq \(cseq))")
        }
        if line.hasPrefix("GET_PARAMETER") || line.hasPrefix("OPTIONS") {
            lastKeepAliveCseq = cseq
        }
        var text = line + "\r\n"
        text += "CSeq: \(cseq)\r\n"
        if !session.isEmpty { text += "Session: \(session)\r\n" }
        if let header = authHeader ?? authChallenge.flatMap({ challenge -> String? in
            let parts = line.split(separator: " ").map(String.init)
            guard let method = parts.first, parts.count > 1 else { return nil }
            authNc += 1
            return DigestAuth.digestHeader(
                challenge: challenge,
                method: method,
                uri: parts[1],
                username: username,
                password: password,
                nc: authNc,
                cnonce: cnonce
            )
        }) {
            text += "Authorization: \(header)\r\n"
        }
        for header in headers {
            text += header + "\r\n"
        }
        text += "\r\n"
        try writeAll(Data(text.utf8))
        if readResponse {
            return readHeader()
        }
        return ""
    }

    private func writeAll(_ data: Data) throws {
        let s = currentFd()
        if s < 0 { throw RtspError.socket("socket closed") }
        let total = data.count
        try data.withUnsafeBytes { raw in
            guard let base = raw.baseAddress else { return }
            var sent = 0
            while sent < total {
                let n = Darwin.send(s, base.advanced(by: sent), total - sent, 0)
                if n <= 0 {
                    if n < 0 && errno == EINTR { continue }
                    throw RtspError.socket("send failed: \(String(cString: strerror(errno)))")
                }
                sent += n
            }
        }
    }

    private func readHeader() -> String {
        let s = currentFd()
        if s < 0 { return "" }
        var out: [UInt8] = []
        out.reserveCapacity(256)
        var byte: UInt8 = 0
        while isRunning() || out.isEmpty {
            let n = recv(s, &byte, 1, 0)
            if n <= 0 {
                if n < 0 && errno == EINTR { continue }
                break
            }
            out.append(byte)
            if out.count >= 4 && out[out.count - 4] == 13 && out[out.count - 3] == 10
                && out[out.count - 2] == 13 && out[out.count - 1] == 10 {
                break
            }
            if out.count > 16_384 { break }
        }
        return String(bytes: out, encoding: .ascii) ?? ""
    }

    // MARK: - Stream

    private func streamLoop() throws {
        let s = currentFd()
        if s < 0 { return }
        setReadTimeout(1.0)
        var chunk = [UInt8](repeating: 0, count: 65_536)
        var pending: [UInt8] = []
        var lastKeepAlive = nowMs()
        lastAuMs = lastKeepAlive

        while isRunning() {
            let now = nowMs()
            // Keepalive por TEMPO, não só no timeout de leitura.
            if now - lastKeepAlive > Self.keepAliveMs {
                sendKeepAlive()
                lastKeepAlive = now
            }
            // Vídeo começou e parou de chegar com o TCP vivo: reconecta.
            if auCount > 0 && now - lastAuMs > Self.stallTimeoutMs {
                let secs = (now - lastAuMs) / 1000
                YooLog.shared.add("WARN", "RTSP", "sem vídeo há \(secs)s; refazendo a sessão")
                throw RtspError.socket("stream stalled (\(secs)s without video)")
            }
            // Pacotes de vídeo fluindo e NENHUM access unit fechado em 10s.
            if !noAuWarned && firstVideoPacketMs > 0 && auCount == 0
                && now - firstVideoPacketMs > Self.noAuTimeoutMs {
                noAuWarned = true
                YooLog.shared.add(
                    "WARN", "RTSP",
                    "vídeo chega há \(Self.noAuTimeoutMs / 1000)s sem fechar nenhum access unit"
                )
            }
            // Palpite de codec e nenhum quadro até agora: troca para o outro.
            if codecLocked && codecGuessed && !frameDecoded && auCount > 0
                && codecLockedAt > 0 && now - codecLockedAt > Self.guessTimeoutMs {
                let next: CodecProbe.Codec = codecIsAvc ? .hevc : .avc
                let nextName = codecIsAvc ? "HEVC" : "AVC"
                YooLog.shared.add("WARN", "RTSP", "palpite de codec revertido para \(nextName) (sem quadro)")
                lockCodec(next, guessed: false, source: "reversao")
            }

            let chunkSize = chunk.count
            let n = chunk.withUnsafeMutableBytes { raw -> Int in
                guard let base = raw.baseAddress else { return -1 }
                return recv(s, base, chunkSize, 0)
            }
            if n < 0 {
                if errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR { continue }
                break
            }
            if n == 0 { break }
            let received = Array(chunk[0..<n])
            let data = pending.isEmpty ? received : pending + received
            var off = 0
            while off + 4 <= data.count {
                if data[off] == 0x24 {
                    let channel = Int(data[off + 1])
                    let len = (Int(data[off + 2]) << 8) | Int(data[off + 3])
                    if off + 4 + len > data.count { break }
                    if channel == videoChannel || channel == audioChannel {
                        handleRtp(data, off: off + 4, len: len, channel: channel)
                    }
                    off += 4 + len
                } else {
                    let end = indexOfHeaderEnd(data, from: off)
                    if end < 0 { break }
                    let headerBytes = Array(data[off..<end])
                    let text = String(bytes: headerBytes, encoding: .ascii) ?? ""
                    let firstLine = text.components(separatedBy: .newlines).first ?? ""
                    let code = firstGroup(#"RTSP/\d\.\d (\d{3})"#, in: firstLine).flatMap(Int.init)
                    let respCseq = firstGroup(#"CSeq:\s*(\d+)"#, in: text, caseInsensitive: true).flatMap(Int.init)
                    var ptzCommand: String?
                    if let respCseq {
                        ptzByCseqLock.lock()
                        ptzCommand = ptzByCseq.removeValue(forKey: respCseq)
                        ptzByCseqLock.unlock()
                    }
                    if let code, let ptzCommand {
                        YooLog.shared.add("INFO", "PTZ", "resposta \(code) para \(ptzCommand) (CSeq \(respCseq ?? -1))")
                        listener?.rtspOnPtzResult(code: code, command: ptzCommand)
                    } else if let code, respCseq == lastKeepAliveCseq {
                        if code >= 400 {
                            if code == 454 || code == 401 || code == 403 {
                                YooLog.shared.add("WARN", "RTSP", "keepalive recusado (\(code)); refazendo a sessão")
                                throw RtspError.socket("keepalive rejected: \(code)")
                            }
                            if code == 405 {
                                keepAliveWithOptions = true
                                YooLog.shared.add("INFO", "RTSP", "keepalive por OPTIONS")
                            }
                        } else if !keepAliveOkLogged {
                            keepAliveOkLogged = true
                            YooLog.shared.add("INFO", "RTSP", "keepalive OK (CSeq \(respCseq ?? -1))")
                        }
                    } else if let code, code >= 400 {
                        YooLog.shared.add("ERROR", "RTSP", "camera respondeu: \(firstLine)")
                        throw RtspError.socket("camera replied: \(firstLine)")
                    }
                    off = end
                }
            }
            pending = off >= data.count ? [] : Array(data[off...])
        }
    }

    private func handleRtp(_ data: [UInt8], off: Int, len: Int, channel: Int) {
        if len < 12 { return }
        let b0 = Int(data[off])
        if (b0 >> 6) != 2 { return } // versão RTP
        let csrc = b0 & 0x0F
        let hasExt = (b0 & 0x10) != 0
        let b1 = Int(data[off + 1])
        let marker = (b1 & 0x80) != 0
        let payloadType = b1 & 0x7F
        let ts = (UInt32(data[off + 4]) << 24) | (UInt32(data[off + 5]) << 16)
            | (UInt32(data[off + 6]) << 8) | UInt32(data[off + 7])
        var headerLen = 12 + 4 * csrc
        if hasExt {
            if len < headerLen + 4 { return }
            let extWords = (Int(data[off + headerLen + 2]) << 8) | Int(data[off + headerLen + 3])
            headerLen += 4 + 4 * extWords
        }
        if headerLen >= len { return }
        let payloadLen = len - headerLen
        let payload = Data(data[(off + headerLen)..<(off + len)])

        // Áudio: canal próprio ou G.711 multiplexado no canal de vídeo.
        let pm = (payloadType == Self.ptPcmu || payloadType == Self.ptPcma || sdpAudioPts.contains(payloadType))
            ? payloadType : -1
        if channel == audioChannel && channel != videoChannel {
            if pm >= 0 { listener?.rtspOnAudio(payload, payloadType: payloadType, rtpTimestamp: ts) }
            return
        }
        if pm >= 0 {
            listener?.rtspOnAudio(payload, payloadType: payloadType, rtpTimestamp: ts)
            return
        }
        if payloadLen <= 0 { return }
        if !sdpVideoPts.isEmpty && !sdpVideoPts.contains(payloadType) { return }

        let now = nowMs()
        lastVideoPacketMs = now
        if firstVideoPacketMs == 0 { firstVideoPacketMs = now }
        if !firstPacketLogged {
            firstPacketLogged = true
            YooLog.shared.add("INFO", "RTSP", "1o pacote de vídeo: ch=\(channel) pt=\(payloadType) \(payloadLen)B")
        }

        if !codecLocked {
            if let fromSdp = sdpCodec {
                lockCodec(fromSdp, guessed: false, source: "SDP")
            } else if let verdict = videoProbe.observe(firstByte: payload.first ?? 0, length: payloadLen) {
                lockCodec(verdict, guessed: false, source: "probe")
            } else if pendingVideo.count >= Self.maxPendingVideo {
                lockCodec(.hevc, guessed: true, source: "palpite")
            } else {
                pendingVideo.append((payload, marker, ts))
                return
            }
        }

        emit(depacketizer.onRtpPayload(payload, marker: marker, ts: ts))
    }

    private func lockCodec(_ codec: CodecProbe.Codec, guessed: Bool = false, source: String = "probe") {
        let initial = !codecLocked
        codecLocked = true
        codecGuessed = guessed
        codecLockedAt = nowMs()
        let avc = codec == .avc
        codecIsAvc = avc
        depacketizer = avc ? AvcDepacketizer() : HevcDepacketizer()
        YooLog.shared.add(
            "INFO", "RTSP",
            (avc ? "codec do vídeo: AVC (H.264)" : "codec do vídeo: HEVC (H.265)") +
                " [\(source)\(guessed ? ", palpite" : "")]"
        )
        let sps = sdpSps
        let pps = sdpPps
        let vps = avc ? nil : sdpVps
        listener?.rtspOnVideoCodec(avc: avc, sps: sps, pps: pps, vps: vps, guessed: guessed, source: source)
        if initial {
            let pending = pendingVideo
            pendingVideo.removeAll()
            for item in pending {
                emit(depacketizer.onRtpPayload(item.payload, marker: item.marker, ts: item.ts))
            }
        } else {
            pendingVideo.removeAll()
            firstTs = -1
        }
    }

    private func emit(_ unit: AccessUnit?) {
        guard let unit else { return }
        if !firstAuLogged {
            firstAuLogged = true
            YooLog.shared.add("INFO", "RTSP", "1o access unit: \(unit.nals.count) NALs")
        }
        auCount += 1
        lastAuMs = nowMs()
        if firstTs < 0 { firstTs = Int64(unit.rtpTimestamp) }
        var delta = Int64(unit.rtpTimestamp) - firstTs
        if delta < 0 { delta += 0x1_0000_0000 }
        let ptsUs = delta * 1_000_000 / Self.rtpClock
        listener?.rtspOnAccessUnit(unit.nals, ptsUs: ptsUs)
    }

    private func indexOfHeaderEnd(_ data: [UInt8], from: Int) -> Int {
        var i = from
        while i + 4 <= data.count {
            if data[i] == 13 && data[i + 1] == 10 && data[i + 2] == 13 && data[i + 3] == 10 {
                return i + 4
            }
            i += 1
        }
        return -1
    }

    private func sendKeepAlive() {
        let url = sessionUrl.isEmpty ? baseUrl : sessionUrl
        let line = keepAliveWithOptions ? "OPTIONS \(url) RTSP/1.0" : "GET_PARAMETER \(url) RTSP/1.0"
        _ = try? request(line, headers: [], readResponse: false)
    }

    // MARK: - PTZ

    /// PTZ pela MESMA sessão do stream (a câmera aceita poucas sessões
    /// simultâneas). A resposta chega pelo streamLoop e é reportada em
    /// rtspOnPtzResult, com o CSeq casado com o comando.
    func sendPtz(_ command: String) {
        if !isRunning() {
            listener?.rtspOnError("PTZ \(command): not connected", authRequired: false)
            return
        }
        ptzCond.lock()
        if ptzQueue.count >= 32 {
            ptzQueue.removeFirst()
        }
        ptzQueue.append(command)
        ptzCond.signal()
        ptzCond.unlock()
    }

    private func ptzLoop() {
        while true {
            ptzCond.lock()
            while ptzQueue.isEmpty && isRunning() {
                ptzCond.wait()
            }
            if ptzQueue.isEmpty && !isRunning() {
                ptzCond.unlock()
                break
            }
            let command = ptzQueue.removeFirst()
            ptzCond.unlock()
            do {
                let url = sessionUrl.isEmpty ? baseUrl : sessionUrl
                _ = try request(
                    "SET_PARAMETER \(url) RTSP/1.0",
                    headers: ["Content-type: ptzCmd: \(command)"],
                    readResponse: false,
                    ptzTag: command
                )
            } catch {
                YooLog.shared.add("WARN", "PTZ", "falha ao enviar \(command): \((error as? RtspError)?.message ?? "\(error)")")
            }
        }
        ptzCond.lock()
        ptzQueue.removeAll()
        ptzCond.unlock()
    }

    // MARK: - Regex helper

    private func firstGroup(
        _ pattern: String,
        in string: String,
        caseInsensitive: Bool = false
    ) -> String? {
        let options: NSRegularExpression.Options = caseInsensitive ? [.caseInsensitive] : []
        guard let regex = try? NSRegularExpression(pattern: pattern, options: options) else { return nil }
        let ns = string as NSString
        let range = NSRange(location: 0, length: ns.length)
        guard let result = regex.firstMatch(in: string, options: [], range: range) else { return nil }
        let groupRange = result.range(at: 1)
        if groupRange.location == NSNotFound { return nil }
        return ns.substring(with: groupRange)
    }
}
