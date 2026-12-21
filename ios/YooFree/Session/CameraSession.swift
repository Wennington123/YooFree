import Foundation

/// Junta cliente RTSP + renderer + áudio + gravador MP4 + ONVIF numa sessão só.
/// Porte de `app/src/main/java/br/yoofree/app/CameraSession.kt`.
final class CameraSession: RtspClientListener {
    private let host: String
    private let port: Int
    private let path: String
    private let password: String
    private let username: String
    private let ptzMode: String
    private let renderer: VideoRenderer
    private let builder = VideoSampleBuilder()
    private let audio = AudioPlayer()
    private let onvif: OnvifPtz
    private let lock = NSLock()
    private var clientInstance: RtspClient?

    private var useOnvif = false
    private var recorder: Mp4Recorder?
    private var sawError = false
    private var awaitingKeyframe = true
    private var firstFrameSent = false

    var onState: ((String) -> Void)?
    var onFirstFrame: (() -> Void)?
    var onLost: (() -> Void)?
    var onEnded: (() -> Void)?

    private var displayHost: String {
        port == 554 ? host : "\(host):\(port)"
    }

    init(
        host: String,
        port: Int = 554,
        password: String = "",
        username: String = "admin",
        path: String = "onvif1",
        ptzMode: String = "auto",
        renderer: VideoRenderer
    ) {
        self.host = host
        self.port = port
        self.path = path
        self.password = password
        self.username = username
        self.ptzMode = ptzMode
        self.renderer = renderer
        self.onvif = OnvifPtz(host: host, username: username, password: password)
    }

    func connect() {
        sawError = false
        firstFrameSent = false
        awaitingKeyframe = true
        renderer.onFirstFrame = { [weak self] in
            guard let self else { return }
            self.clientInstance?.markFrameDecoded()
            if !self.firstFrameSent {
                self.firstFrameSent = true
                DispatchQueue.main.async { self.onFirstFrame?() }
            }
        }
        state(L10n.f("status_connecting", displayHost))
        let rtsp = RtspClient(
            host: host,
            port: port,
            path: path,
            password: password,
            username: username,
            listener: self
        )
        clientInstance = rtsp
        rtsp.start()
        switch ptzMode {
        case "rtsp":
            useOnvif = false
            YooLog.shared.add("INFO", "PTZ", "modo RTSP (SET_PARAMETER)")
        case "onvif":
            useOnvif = true
            onvif.probe { [weak self] ok in
                if !ok { self?.useOnvif = false }
            }
        default:
            onvif.probe { [weak self] ok in
                self?.useOnvif = ok
            }
        }
    }

    func disconnect() {
        clientInstance?.stop()
        onvif.shutdown()
        stopRecordingSilently()
        renderer.onFirstFrame = nil
        renderer.reset()
        audio.release()
    }

    func setAudioEnabled(_ enabled: Bool) {
        audio.enabled = enabled
    }

    func ptz(_ command: String) {
        if useOnvif {
            onvif.send(command) { [weak self] in
                guard let self else { return }
                self.useOnvif = false
                YooLog.shared.add("WARN", "PTZ", "ONVIF falhou em \(command); usando RTSP")
                if self.ptzMode != "onvif" {
                    self.clientInstance?.sendPtz(command)
                }
            }
        } else {
            clientInstance?.sendPtz(command)
        }
    }

    /// App em segundo plano segura as tentativas de reconexão.
    func setRetryAllowed(_ allowed: Bool) {
        clientInstance?.setRetryAllowed(allowed)
    }

    // MARK: - Gravação

    var isRecording: Bool {
        lock.lock()
        defer { lock.unlock() }
        return recorder != nil
    }

    @discardableResult
    func toggleRecording() -> Bool {
        if let current = takeRecorder() {
            let samples = current.sampleCount
            let bytes = current.fileBytes
            current.stop { [weak self] error in
                if let error {
                    self?.state(L10n.f("status_recording_failed", error))
                } else {
                    self?.state(L10n.f("status_recording_saved", samples, Int(bytes / 1024)))
                }
            }
            return false
        }
        guard builder.hasCompleteCSD,
              let sps = builder.sps,
              let pps = builder.pps else {
            state(L10n.t("status_wait_video"))
            return false
        }
        let dir = Self.recordingDirectory()
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyyMMdd_HHmmss"
        let name = "YooFree_\(formatter.string(from: Date())).mp4"
        do {
            let rec = try Mp4Recorder(
                url: dir.appendingPathComponent(name),
                avc: builder.avc,
                sps: sps,
                pps: pps,
                vps: builder.vps
            )
            lock.lock()
            recorder = rec
            lock.unlock()
            YooLog.shared.add("INFO", "REC", "gravação aberta; aguardando primeiro IDR")
            state(L10n.f("status_recording", name))
            return true
        } catch {
            state(L10n.f("status_recording_error", error.localizedDescription))
            return false
        }
    }

    private func takeRecorder() -> Mp4Recorder? {
        lock.lock()
        defer { lock.unlock() }
        let current = recorder
        recorder = nil
        return current
    }

    private func stopRecordingSilently() {
        if let current = takeRecorder() {
            current.stop { _ in }
        }
    }

    static func recordingDirectory() -> URL {
        let base = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first
            ?? URL(fileURLWithPath: NSTemporaryDirectory())
        let dir = base.appendingPathComponent("YooFree", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir
    }

    private func state(_ text: String) {
        DispatchQueue.main.async { [weak self] in
            self?.onState?(text)
        }
    }

    // MARK: - RtspClientListener

    func rtspOnConnected() {
        firstFrameSent = false
        awaitingKeyframe = true
        renderer.reset()
        if let current = currentRecorder() {
            current.waitForNextKeyframe()
        }
        state(L10n.t("status_connected"))
    }

    private func currentRecorder() -> Mp4Recorder? {
        lock.lock()
        defer { lock.unlock() }
        return recorder
    }

    func rtspOnStreamLost() {
        firstFrameSent = false
        DispatchQueue.main.async { [weak self] in
            self?.onLost?()
        }
    }

    func rtspOnRetryIn(delayMs: Int64, attempt: Int, max: Int) {
        DispatchQueue.main.async { [weak self] in
            self?.onLost?()
        }
        state(L10n.f("status_reconnecting", Int(delayMs / 1000), attempt, max))
    }

    func rtspOnGaveUp() {
        sawError = true
        state(L10n.t("status_gave_up"))
    }

    func rtspOnAudio(_ payload: Data, payloadType: Int, rtpTimestamp: UInt32) {
        audio.feed(payload: payload, payloadType: payloadType, rtpTimestamp: rtpTimestamp)
    }

    func rtspOnVideoCodec(avc: Bool, sps: Data?, pps: Data?, vps: Data?, guessed: Bool, source: String) {
        builder.configure(avc: avc, sps: sps, pps: pps, vps: vps)
        awaitingKeyframe = true
        YooLog.shared.add(
            "INFO", "SES",
            "vídeo \(avc ? "AVC" : "HEVC") (fonte=\(source)\(guessed ? ", palpite" : ""))" +
                " CSD=\(builder.hasCompleteCSD ? "SDP" : "aguardando")" +
                " SPS=\(builder.sps?.count ?? 0)B PPS=\(builder.pps?.count ?? 0)B VPS=\(builder.vps?.count ?? 0)B"
        )
    }

    func rtspOnPtzResult(code: Int, command: String) {
        if code < 400 || command == "STOP" || command == "ZOOM_STOP" { return }
        state(L10n.f("status_ptz_refused", command, code))
    }

    func rtspOnAccessUnit(_ nals: [Data], ptsUs: Int64) {
        let csdChanged = builder.updateParameterSets(from: nals)
        if csdChanged {
            awaitingKeyframe = true
            renderer.reset()
        }
        if builder.hasCompleteCSD {
            let keyframe = VideoSampleBuilder.isKeyframe(nals: nals, avc: builder.avc)
            if awaitingKeyframe {
                if keyframe {
                    awaitingKeyframe = false
                }
            }
            if !awaitingKeyframe, let sample = builder.makeSampleBuffer(nals: nals, ptsUs: ptsUs) {
                renderer.enqueue(sample)
            }
        }
        currentRecorder()?.addAccessUnit(nals: nals, ptsUs: ptsUs)
    }

    func rtspOnError(_ message: String, authRequired: Bool) {
        sawError = true
        firstFrameSent = false
        DispatchQueue.main.async { [weak self] in
            self?.onLost?()
        }
        let text = authRequired ? L10n.t("status_password_required") : message
        state(L10n.f("status_error", text))
    }

    func rtspOnDisconnected() {
        if !sawError {
            state(L10n.t("status_disconnected"))
        }
        DispatchQueue.main.async { [weak self] in
            self?.onEnded?()
        }
    }
}
