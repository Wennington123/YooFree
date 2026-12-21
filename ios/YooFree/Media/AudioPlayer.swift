import Foundation
import AVFoundation

/// Toca o áudio RTP das câmeras Yoosee/GW (G.711 A-law/µ-law).
///
/// O áudio chega multiplexado no RTP do vídeo (payload type 8 = A-law,
/// 0 = µ-law) ou num canal intercalado próprio. A taxa de amostragem varia por
/// modelo (8 kHz e 16 kHz); como essas câmeras não entregam SDP, inferimos pelo
/// delta dos timestamps RTP (160 ticks = 8 kHz, 320 = 16 kHz).
final class AudioPlayer {
    private let lock = NSLock()
    private var engine: AVAudioEngine?
    private var player: AVAudioPlayerNode?
    private var format: AVAudioFormat?
    private var sampleRate = 0
    private var lastTs: Int64 = -1
    private var _enabled = true

    var enabled: Bool {
        get {
            lock.lock()
            defer { lock.unlock() }
            return _enabled
        }
        set {
            lock.lock()
            _enabled = newValue
            let shouldRelease = !newValue
            lock.unlock()
            if shouldRelease { release() }
        }
    }

    func feed(payload: Data, payloadType: Int, rtpTimestamp: UInt32) {
        guard enabled, !payload.isEmpty else { return }
        lock.lock()
        let ts = Int64(rtpTimestamp)
        if sampleRate == 0 {
            if lastTs < 0 {
                lastTs = ts
                lock.unlock()
                return
            }
            let delta = (ts - lastTs) & 0xFFFF_FFFF
            if (240...400).contains(delta) {
                sampleRate = 16000
            } else {
                sampleRate = 8000
            }
            lastTs = ts
            YooLog.shared.add("INFO", "AUD", "taxa de áudio inferida: \(sampleRate) Hz (delta \(delta))")
        }
        let rate = sampleRate
        lock.unlock()

        let samples: [Int16]
        switch payloadType {
        case 8: samples = Self.alawToPcm(payload)
        case 0: samples = Self.ulawToPcm(payload)
        default: return
        }
        play(samples: samples, rate: rate)
    }

    func release() {
        lock.lock()
        let e = engine
        let p = player
        engine = nil
        player = nil
        format = nil
        sampleRate = 0
        lastTs = -1
        lock.unlock()
        p?.stop()
        e?.stop()
    }

    private func play(samples: [Int16], rate: Int) {
        lock.lock()
        defer { lock.unlock() }
        guard _enabled else { return }
        if player == nil || engine == nil {
            guard startEngineLocked(rate: rate) else { return }
        }
        guard let player, let format else { return }
        let frameCount = AVAudioFrameCount(samples.count)
        guard let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frameCount) else { return }
        buffer.frameLength = frameCount
        if let channel = buffer.int16ChannelData?[0] {
            let count = samples.count
            samples.withUnsafeBufferPointer { src in
                if let base = src.baseAddress {
                    channel.update(from: base, count: count)
                }
            }
        } else if let channel = buffer.floatChannelData?[0] {
            for i in 0..<samples.count {
                channel[i] = Float(samples[i]) / 32768.0
            }
        }
        player.scheduleBuffer(buffer, completionHandler: nil)
        if !player.isPlaying { player.play() }
    }

    private func startEngineLocked(rate: Int) -> Bool {
        let engine = AVAudioEngine()
        let player = AVAudioPlayerNode()
        engine.attach(player)
        guard let format = AVAudioFormat(
            commonFormat: .pcmFormatInt16,
            sampleRate: Double(rate),
            channels: 1,
            interleaved: true
        ) else { return false }
        engine.connect(player, to: engine.mainMixerNode, format: format)
        do {
            let session = AVAudioSession.sharedInstance()
            try session.setCategory(.playback, mode: .default, options: [.mixWithOthers])
            try session.setActive(true)
            try engine.start()
            player.play()
        } catch {
            YooLog.shared.add("WARN", "AUD", "áudio indisponível: \(error.localizedDescription)")
            return false
        }
        self.engine = engine
        self.player = player
        self.format = format
        return true
    }

    // MARK: - G.711

    static func alawToPcm(_ src: Data) -> [Int16] {
        var out = [Int16]()
        out.reserveCapacity(src.count)
        for byte in src {
            out.append(alawToPcm16(Int(byte)))
        }
        return out
    }

    static func ulawToPcm(_ src: Data) -> [Int16] {
        var out = [Int16]()
        out.reserveCapacity(src.count)
        for byte in src {
            out.append(ulawToPcm16(Int(byte)))
        }
        return out
    }

    static func alawToPcm16(_ aLaw: Int) -> Int16 {
        let a = aLaw ^ 0x55
        var t = (a & 0x0F) << 4
        let seg = (a & 0x70) >> 4
        switch seg {
        case 0:
            t += 8
        case 1:
            t += 0x108
        default:
            t += 0x108
            t = t << (seg - 1)
        }
        let value = (a & 0x80) != 0 ? t : -t
        return Int16(clamping: value)
    }

    static func ulawToPcm16(_ uLaw: Int) -> Int16 {
        let u = (~uLaw) & 0xFF
        var t = ((u & 0x0F) << 3) + 0x84
        t = t << ((u & 0x70) >> 4)
        let value = (u & 0x80) != 0 ? (0x84 - t) : (t - 0x84)
        return Int16(clamping: value)
    }
}
