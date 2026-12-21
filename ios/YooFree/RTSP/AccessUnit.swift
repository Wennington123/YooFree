import Foundation

/// Um access unit de vídeo remontado a partir dos pacotes RTP.
struct AccessUnit {
    let nals: [Data]
    let rtpTimestamp: UInt32
}

/// Contrato comum entre o depacketizer HEVC e o H.264.
protocol VideoDepacketizer: AnyObject {
    func onRtpPayload(_ payload: Data, marker: Bool, ts: UInt32) -> AccessUnit?
}
