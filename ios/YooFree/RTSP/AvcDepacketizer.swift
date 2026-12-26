import Foundation

/// Depacketizer H.264 / AVC sobre RTP (RFC 6184).
///
/// A câmera pode mandar:
///  - tipo 1..23: NAL unit único
///  - tipo 24   : STAP-A (vários NALs agregados)
///  - tipo 28   : FU-A (fragmentado)
///  - tipo 29   : FU-B (fragmentado, com DON — raro em RTSP)
///
/// O bit marker do RTP indica o fim de um access unit. Nem toda câmera seta o
/// bit (issue #28: pacotes fluindo, tela preta "Conectado" para sempre e nenhum
/// access unit fechado). Nesses firmwares quem delimita o AU é a troca de
/// timestamp do RTP (RFC 6184 5.4.1): timestamp novo = quadro novo, o anterior
/// está completo.
final class AvcDepacketizer: VideoDepacketizer {
    private var au: [Data] = []
    private var fu = Data()
    /// Timestamp do AU sendo acumulado.
    private var auTs: Int64 = -1

    func onRtpPayload(_ payload: Data, marker: Bool, ts: UInt32) -> AccessUnit? {
        let bytes = [UInt8](payload)
        let length = bytes.count
        if length < 1 { return nil }

        let ts64 = Int64(ts)
        // Timestamp novo = quadro novo (RFC 6184 5.4.1): fecha o AU pendente
        // sem depender do bit marker — firmware sem marker deixava a tela
        // preta "Conectado" para sempre (issue #28). Fragmento de FU que
        // atravessou a fronteira ficou sem final: descarta para não vazar
        // no próximo.
        if ts64 != auTs {
            let flushed = au.isEmpty ? nil : AccessUnit(nals: au, rtpTimestamp: UInt32(truncatingIfNeeded: auTs))
            au.removeAll(keepingCapacity: true)
            fu.removeAll(keepingCapacity: true)
            accumulate(bytes, ts: ts64)
            // O pacote atual entrou no AU novo: devolve o anterior e o novo
            // fecha na próxima fronteira (marker ou troca de ts).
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
        let type = Int(bytes[0] & 0x1F)
        auTs = ts

        switch type {
        case 1...23:
            au.append(Data(bytes))

        case 24: // STAP-A: [size16][NAL]...
            var i = 1
            while i + 2 <= length {
                let l = (Int(bytes[i]) << 8) | Int(bytes[i + 1])
                i += 2
                if l <= 0 || i + l > length { break }
                au.append(Data(bytes[i..<(i + l)]))
                i += l
            }

        case 28, 29: // FU-A / FU-B
            if type == 28 && length < 2 { return }
            if type == 29 && length < 3 { return }
            let fuHeader = type == 28 ? bytes[1] : bytes[2]
            let start = (fuHeader & 0x80) != 0
            let end = (fuHeader & 0x40) != 0
            let fuType = fuHeader & 0x1F
            let dataOffset = type == 28 ? 2 : 3
            if start {
                fu = Data()
                // NAL header reconstruído: F|NRI do indicator + tipo do FU header.
                fu.append((bytes[0] & 0xE0) | fuType)
            }
            let collecting = start || !fu.isEmpty
            if collecting && length > dataOffset {
                fu.append(contentsOf: bytes[dataOffset..<length])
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
