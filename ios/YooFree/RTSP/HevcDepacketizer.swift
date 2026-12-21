import Foundation

/// Depacketizer HEVC / H.265 sobre RTP (RFC 7798).
///
/// A câmera Yoosee manda H.265 em unidades RTP com payload type dinâmico:
///  - tipo <= 47: NAL unit único
///  - tipo 48  : AP (aggregation packet)
///  - tipo 49  : FU (fragmentation unit)
///  - tipo 50  : PACI (ignorado)
///
/// O bit marker do RTP indica o fim de um access unit. Nem toda câmera seta o
/// bit (issue #28): nesses firmwares quem delimita o AU é a troca de timestamp
/// do RTP (RFC 7798 7.2.2) — timestamp novo = quadro novo.
final class HevcDepacketizer: VideoDepacketizer {
    private var au: [Data] = []
    private var fu = Data()
    /// Timestamp do AU sendo acumulado.
    private var auTs: Int64 = -1

    func onRtpPayload(_ payload: Data, marker: Bool, ts: UInt32) -> AccessUnit? {
        let bytes = [UInt8](payload)
        let length = bytes.count
        if length < 2 { return nil }

        let ts64 = Int64(ts)
        // Timestamp novo = quadro novo (RFC 7798 7.2.2): fecha o AU pendente
        // sem depender do bit marker — firmware sem marker deixava a tela
        // preta "Conectado" para sempre (issue #28). Fragmento de FU que
        // atravessou a fronteira ficou sem final: descarta para não vazar
        // no próximo.
        if ts64 != auTs {
            let flushed = au.isEmpty ? nil : AccessUnit(nals: au, rtpTimestamp: UInt32(truncatingIfNeeded: auTs))
            au.removeAll(keepingCapacity: true)
            fu.removeAll(keepingCapacity: true)
            accumulate(bytes, ts: ts64)
            if let flushed { return flushed }
        } else {
            accumulate(bytes, ts: ts64)
        }

        if marker && !au.isEmpty {
            let out = AccessUnit(nals: au, rtpTimestamp: ts)
            au.removeAll(keepingCapacity: true)
            return out
        }
        return nil
    }

    private func accumulate(_ bytes: [UInt8], ts: Int64) {
        let length = bytes.count
        let type = Int((bytes[0] >> 1) & 0x3F)
        auTs = ts

        switch type {
        case 0...47:
            au.append(Data(bytes))

        case 48: // AP: [size16][NAL]...
            var i = 2
            while i + 2 <= length {
                let l = (Int(bytes[i]) << 8) | Int(bytes[i + 1])
                i += 2
                if i + l > length { break }
                au.append(Data(bytes[i..<(i + l)]))
                i += l
            }

        case 49: // FU: payload[0..1] header, payload[2] FU header, dados a partir de [3]
            if length < 3 { return }
            let fuHeader = bytes[2]
            let start = (fuHeader & 0x80) != 0
            let end = (fuHeader & 0x40) != 0
            let fuType = fuHeader & 0x3F
            if start {
                fu = Data()
                let h0: UInt8 = (bytes[0] & 0x81) | UInt8((Int(fuType) << 1) & 0x7E)
                fu.append(h0)
                fu.append(bytes[1])
            }
            let collecting = start || !fu.isEmpty
            if collecting && length > 3 {
                fu.append(contentsOf: bytes[3..<length])
            }
            if end && !fu.isEmpty {
                au.append(fu)
                fu = Data()
            }

        default:
            break
        }
    }
}
