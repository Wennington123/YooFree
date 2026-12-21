import Foundation
import SwiftUI
import Combine
import UIKit

/// Estado da UI e ações do usuário. Porte de `CameraViewModel.kt`.
final class CameraController: ObservableObject {
    let settings: AppSettings
    let renderer = VideoRenderer()

    @Published var host: String {
        didSet { settings.lastAddress = host }
    }
    @Published var password = ""
    @Published var status: String
    @Published var connected = false
    /// Há vídeo de verdade na tela (primeiro frame decodificado).
    @Published var streaming = false
    @Published var recording = false
    @Published var zoom: CGFloat = 1.0
    @Published var offsetX: CGFloat = 0
    @Published var offsetY: CGFloat = 0
    @Published var rotation = 0
    @Published var scanning = false
    @Published var foundHosts: [String] = []
    @Published var audioOn = true
    /// 3+ quedas em 10 min: sugere manter o app aberto / tela ligada.
    @Published var batteryHint = false

    private var viewW: CGFloat = 0
    private var viewH: CGFloat = 0
    private var scanner: LanScanner?
    private var session: CameraSession?
    private var foreground = true
    private var dropTimes: [Date] = []

    private var repeatCommand: String?
    private var repeatStopCmd = "STOP"
    private var repeatWork: DispatchWorkItem?
    private var repeatStartedAt: Date?

    private static let maxZoom: CGFloat = 5.0
    private static let ptzRepeatInterval: TimeInterval = 0.4

    init(settings: AppSettings) {
        self.settings = settings
        self.host = settings.lastAddress
        self.status = L10n.t("status_stopped")
    }

    deinit {
        scanner?.cancel()
        cancelRepeat()
        session?.disconnect()
    }

    func setViewSize(_ size: CGSize) {
        viewW = size.width
        viewH = size.height
    }

    var viewCenter: CGPoint {
        CGPoint(x: viewW / 2, y: viewH / 2)
    }

    func dismissBatteryHint() {
        batteryHint = false
    }

    func toggleConnection() {
        if connected {
            cancelRepeat()
            session?.disconnect()
            session = nil
            connected = false
            streaming = false
            recording = false
            return
        }
        guard let addr = NetAddress.parse(host) else {
            status = L10n.t("status_invalid_address")
            return
        }
        let pass = addr.password ?? password.trimmingCharacters(in: .whitespacesAndNewlines)
        let path = addr.path ?? ((addr.port == 10554 || addr.port == 10555) ? "tcp/av0_0" : "onvif1")
        YooLog.shared.add(
            "INFO", "SES",
            "conectando \(addr.host):\(addr.port) path=\(path) user=\(addr.username) modo_ptz=\(settings.ptzMode)"
        )
        let s = CameraSession(
            host: addr.host,
            port: addr.port,
            password: pass,
            username: addr.username,
            path: path,
            ptzMode: settings.ptzMode,
            renderer: renderer
        )
        s.onState = { [weak self] message in
            self?.status = message
        }
        s.onFirstFrame = { [weak self] in
            self?.streaming = true
        }
        s.onLost = { [weak self] in
            self?.streaming = false
            self?.noteDrop()
        }
        s.onEnded = { [weak self] in
            guard let self else { return }
            self.cancelRepeat()
            self.session?.disconnect()
            self.session = nil
            self.connected = false
            self.streaming = false
            self.recording = false
        }
        s.setRetryAllowed(foreground)
        s.setAudioEnabled(audioOn)
        session = s
        s.connect()
        connected = true
    }

    /// App saiu da tela: segura as reconexões em vez de bater na câmera.
    func setAppForeground(_ value: Bool) {
        foreground = value
        session?.setRetryAllowed(value)
    }

    private func noteDrop() {
        let now = Date()
        dropTimes.append(now)
        dropTimes.removeAll { now.timeIntervalSince($0) > 10 * 60 }
        if dropTimes.count >= 3 && !batteryHint {
            batteryHint = true
            YooLog.shared.add("WARN", "SES", "3 quedas em 10 min; sugerindo manter o app aberto")
        }
    }

    func toggleRecording() {
        guard let s = session else { return }
        recording = s.toggleRecording()
    }

    // MARK: - PTZ

    func ptz(_ command: String) {
        session?.ptz(invertPtz(command))
    }

    func ptzStart(_ direction: String) {
        YooLog.shared.add("INFO", "PTZ", "toque DOWN \(direction)")
        beginRepeat(invertPtz(direction), stopCmd: "STOP")
    }

    func ptzStop(_ direction: String) {
        YooLog.shared.add("INFO", "PTZ", "toque UP \(direction)")
        endRepeat(cmd: invertPtz(direction))
    }

    func cameraZoomStart(zoomIn: Bool) {
        let cmd = zoomIn ? "ZOOM_IN" : "ZOOM_OUT"
        YooLog.shared.add("INFO", "PTZ", "toque DOWN \(cmd)")
        beginRepeat(cmd, stopCmd: "ZOOM_STOP")
    }

    func cameraZoomStop(zoomIn: Bool) {
        let cmd = zoomIn ? "ZOOM_IN" : "ZOOM_OUT"
        YooLog.shared.add("INFO", "PTZ", "toque UP \(cmd)")
        endRepeat(cmd: cmd)
    }

    private func invertPtz(_ command: String) -> String {
        guard settings.ptzInvert else { return command }
        switch command {
        case "UP": return "DOWN"
        case "DOWN": return "UP"
        case "LEFT": return "RIGHT"
        case "RIGHT": return "LEFT"
        default: return command
        }
    }

    private func beginRepeat(_ cmd: String, stopCmd: String) {
        if repeatCommand == cmd { return }
        endRepeat(sendStop: true)
        repeatStopCmd = stopCmd
        repeatCommand = cmd
        repeatStartedAt = Date()
        session?.ptz(cmd)
        scheduleRepeat(cmd)
    }

    private func scheduleRepeat(_ cmd: String) {
        let work = DispatchWorkItem { [weak self] in
            guard let self, self.repeatCommand == cmd else { return }
            self.session?.ptz(cmd)
            self.scheduleRepeat(cmd)
        }
        repeatWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.ptzRepeatInterval, execute: work)
    }

    private func endRepeat(cmd: String? = nil, sendStop: Bool = true) {
        guard let active = repeatCommand else { return }
        if let cmd, cmd != active { return }
        repeatWork?.cancel()
        repeatWork = nil
        repeatCommand = nil
        let duration = repeatStartedAt.map { Int(Date().timeIntervalSince($0) * 1000) } ?? 0
        repeatStartedAt = nil
        YooLog.shared.add(
            "INFO", "PTZ",
            "fim \(active) (\(duration)ms)" + (sendStop ? "; enviando \(repeatStopCmd)" : "")
        )
        if sendStop { session?.ptz(repeatStopCmd) }
    }

    private func cancelRepeat() {
        endRepeat(sendStop: false)
    }

    func toggleAudio() {
        audioOn.toggle()
        session?.setAudioEnabled(audioOn)
    }

    // MARK: - Zoom / rotação

    func zoomBy(_ delta: CGFloat) {
        if viewW <= 0 || viewH <= 0 {
            zoom = min(max(zoom + delta, 1), Self.maxZoom)
            return
        }
        applyGesture(zoomChange: (zoom + delta) / zoom, panX: 0, panY: 0, cx: viewW / 2, cy: viewH / 2)
    }

    func applyGesture(zoomChange: CGFloat, panX: CGFloat, panY: CGFloat, cx: CGFloat, cy: CGFloat) {
        let w = viewW
        let h = viewH
        if w <= 0 || h <= 0 { return }
        let newZoom = min(max(zoom * zoomChange, 1), Self.maxZoom)
        let f = newZoom / zoom
        let dx = cx - w / 2
        let dy = cy - h / 2
        let nx = offsetX * f + dx * (1 - f) + panX
        let ny = offsetY * f + dy * (1 - f) + panY
        zoom = newZoom
        let swapped = rotation == 90 || rotation == 270
        let contentW = swapped ? newZoom * h : newZoom * w
        let contentH = swapped ? newZoom * w : newZoom * h
        let maxX = max((contentW - w) / 2, 0)
        let maxY = max((contentH - h) / 2, 0)
        offsetX = min(max(nx, -maxX), maxX)
        offsetY = min(max(ny, -maxY), maxY)
    }

    func onDoubleTap(x: CGFloat, y: CGFloat) {
        if zoom > 1.01 {
            resetView()
        } else {
            applyGesture(zoomChange: 2, panX: 0, panY: 0, cx: x, cy: y)
        }
    }

    func resetView() {
        zoom = 1
        offsetX = 0
        offsetY = 0
    }

    func cycleRotation() {
        rotation = (rotation + 90) % 360
        offsetX = 0
        offsetY = 0
    }

    // MARK: - Scanner

    func scanNetwork() {
        if scanning {
            scanner?.cancel()
            scanner = nil
            scanning = false
            status = L10n.t("status_scan_cancelled")
            return
        }
        foundHosts = []
        scanning = true
        status = L10n.t("status_scanning")
        let s = LanScanner(
            onFound: { [weak self] ip in
                guard let self else { return }
                DispatchQueue.main.async {
                    if !self.foundHosts.contains(ip) { self.foundHosts.append(ip) }
                    self.status = L10n.f("status_camera_found", ip)
                }
            },
            onDone: { [weak self] in
                guard let self else { return }
                DispatchQueue.main.async {
                    self.scanning = false
                    self.scanner = nil
                    if self.foundHosts.isEmpty {
                        self.status = L10n.t("status_no_camera")
                    } else {
                        self.status = L10n.t("status_pick_ip")
                    }
                }
            }
        )
        scanner = s
        s.start()
    }

    // MARK: - Diagnóstico

    func diagReport() -> String {
        let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "?"
        let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "?"
        let device = UIDevice.current
        var uts = utsname()
        uname(&uts)
        let model = withUnsafeBytes(of: &uts.machine) { raw -> String in
            let ptr = raw.bindMemory(to: CChar.self)
            return String(cString: ptr.baseAddress!)
        }
        var lines: [String] = []
        lines.append("YooFree iOS v\(version) (\(build))")
        lines.append("Device: \(model) · iOS \(device.systemVersion)")
        lines.append("Connected: \(connected) · Streaming: \(streaming) · Recording: \(recording)")
        lines.append("PTZ mode: \(settings.ptzMode) · invert: \(settings.ptzInvert)")
        lines.append("Address: \(host)")
        lines.append("")
        lines.append("Event log:")
        lines.append(YooLog.shared.snapshot())
        return lines.joined(separator: "\n")
    }

    func reportIssueURL() -> URL? {
        var components = URLComponents(string: "https://github.com/Wennington123/YooFree/issues/new")
        let title = "[iOS] " + L10n.t("report_issue_title")
        let body = diagReport() + "\n\n" + L10n.t("report_issue_hint")
        components?.queryItems = [
            URLQueryItem(name: "title", value: title),
            URLQueryItem(name: "body", value: body),
        ]
        return components?.url
    }

    func openReportIssue() {
        if let url = reportIssueURL() {
            UIApplication.shared.open(url)
        }
    }

    func copyReport() {
        UIPasteboard.general.string = diagReport()
    }
}
