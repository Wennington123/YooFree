import Foundation

/// Descobre se a câmera manda H.264 ou H.265 olhando o primeiro byte dos
/// primeiros pacotes RTP (SPS/PPS/IDR ou fragmentos FU).
final class CodecProbe {
    enum Codec {
        case hevc
        case avc
        case unknown
    }

    private(set) var verdict: Codec = .unknown
    private var hevcVotes = 0
    private var avcVotes = 0
    private let minVotes: Int

    init(minVotes: Int = 6) {
        self.minVotes = minVotes
    }

    /// Alimenta com o primeiro byte do payload RTP. Devolve o veredito na 1a vez.
    func observe(firstByte: UInt8, length: Int) -> Codec? {
        if verdict != .unknown || length < 1 { return nil }
        let b = Int(firstByte)
        switch b {
        case 0x67, 0x68, 0x65:
            avcVotes += 2
        case 0x40, 0x42, 0x44:
            hevcVotes += 2
        case 0x5C, 0x7C:
            avcVotes += 3 // FU-A
        case 0x62:
            hevcVotes += 3 // FU HEVC
        default:
            if ((b >> 1) & 0x3F) == 49 {
                hevcVotes += 1
            } else if (b & 0x1F) == 28 {
                avcVotes += 1
            }
        }
        let leader = max(hevcVotes, avcVotes)
        if leader < minVotes { return nil }
        verdict = hevcVotes > avcVotes ? .hevc : .avc
        return verdict
    }
}
