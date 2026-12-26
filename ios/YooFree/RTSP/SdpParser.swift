import Foundation

/// Informações do SDP usadas pelo cliente: URLs das trilhas, payload types e
/// codec de vídeo (rtpmap + sprop-parameter-sets). Parser pequeno e sem rede
/// para poder ser testado.
struct SdpInfo {
    let videoUrl: String?
    let audioUrl: String?
    let videoPts: Set<Int>
    let audioPts: Set<Int>
    /// "AVC" ou "HEVC" quando o rtpmap/sprop deixam claro; senão nil.
    let videoCodec: String?
    let sps: Data?
    let pps: Data?
    let vps: Data?
}

enum SdpParser {
    static func parse(sdp: String, base: String, host: String, port: Int) -> SdpInfo {
        var section = ""
        var videoControl: String?
        var audioControl: String?
        var videoPts = Set<Int>()
        var audioPts = Set<Int>()
        var rtpmap: [Int: String] = [:]
        var videoCodec: String?
        var sps: Data?
        var pps: Data?
        var vps: Data?

        for raw in sdp.components(separatedBy: .newlines) {
            let line = raw.trimmingCharacters(in: .whitespacesAndNewlines)
            if line.hasPrefix("m=video ") {
                section = "video"
                let parts = line.split(whereSeparator: { $0 == " " || $0 == "\t" }).map(String.init)
                for p in parts.dropFirst(3) {
                    if let pt = Int(p) { videoPts.insert(pt) }
                }
            } else if line.hasPrefix("m=audio ") {
                section = "audio"
                let parts = line.split(whereSeparator: { $0 == " " || $0 == "\t" }).map(String.init)
                for p in parts.dropFirst(3) {
                    if let pt = Int(p) { audioPts.insert(pt) }
                }
            } else if line.hasPrefix("a=rtpmap:") {
                guard let groups = match(#"^a=rtpmap:(\d+)\s+([^/\s]+)"#, line, caseInsensitive: true),
                      let rawPt = groups[1], let pt = Int(rawPt), let rawEnc = groups[2] else { continue }
                let enc = rawEnc.uppercased()
                rtpmap[pt] = enc
                if section == "video" && videoCodec == nil {
                    switch enc {
                    case "H264", "AVC", "X264": videoCodec = "AVC"
                    case "H265", "HEVC": videoCodec = "HEVC"
                    default: break
                    }
                }
            } else if line.hasPrefix("a=control:") {
                let target = String(line.dropFirst("a=control:".count)).trimmingCharacters(in: .whitespacesAndNewlines)
                let url = absoluteUrl(target, base: base, host: host, port: port)
                if section == "video" && videoControl == nil { videoControl = url }
                if section == "audio" && audioControl == nil { audioControl = url }
            } else if line.hasPrefix("a=fmtp:") {
                // sprop-parameter-sets=<sps>,<pps> (AVC); sprop-vps/sps/pps (HEVC)
                if let groups = match(#"sprop-parameter-sets=([^;\s]+)"#, line),
                   let raw = groups[1] {
                    let parts = raw.split(separator: ",", omittingEmptySubsequences: false).map(String.init)
                    if parts.count >= 2 {
                        sps = decodeBase64(parts[0])
                        pps = decodeBase64(parts[1])
                        if videoCodec == nil, let sps { videoCodec = codecFromNal(sps) }
                    }
                }
                if let groups = match(#"(?:^|[;\s])sprop-vps=([^;\s]+)"#, line), let raw = groups[1] {
                    vps = decodeBase64(raw)
                }
                if let groups = match(#"(?:^|[;\s])sprop-sps=([^;\s]+)"#, line), let raw = groups[1] {
                    sps = decodeBase64(raw)
                    if videoCodec == nil, let sps { videoCodec = codecFromNal(sps) }
                }
                if let groups = match(#"(?:^|[;\s])sprop-pps=([^;\s]+)"#, line), let raw = groups[1] {
                    pps = decodeBase64(raw)
                }
            }
        }

        // Se o SDP listou só um PT de vídeo e o rtpmap veio, ok; se faltou
        // m=video, usa os PTs que têm rtpmap de vídeo.
        if videoPts.isEmpty {
            for (pt, enc) in rtpmap where enc == "H264" || enc == "H265" || enc == "HEVC" || enc == "AVC" {
                videoPts.insert(pt)
            }
        }
        if audioPts.isEmpty {
            for (pt, enc) in rtpmap where enc.hasPrefix("PCMA") || enc.hasPrefix("PCMU") || enc == "G711" {
                audioPts.insert(pt)
            }
        }
        return SdpInfo(
            videoUrl: videoControl,
            audioUrl: audioControl,
            videoPts: videoPts,
            audioPts: audioPts,
            videoCodec: videoCodec,
            sps: sps,
            pps: pps,
            vps: vps
        )
    }

    private static func decodeBase64(_ value: String) -> Data? {
        var clean = value.trimmingCharacters(in: .whitespacesAndNewlines)
        clean = clean.trimmingCharacters(in: CharacterSet(charactersIn: "\""))
        guard let data = Data(base64Encoded: clean), !data.isEmpty else { return nil }
        return data
    }

    private static func codecFromNal(_ nal: Data) -> String? {
        guard let b = nal.first else { return nil }
        let low5 = b & 0x1F
        if low5 == 7 || low5 == 8 { return "AVC" }
        let hevcType = (b >> 1) & 0x3F
        if (32...34).contains(hevcType) { return "HEVC" }
        return nil
    }

    private static func absoluteUrl(_ control: String, base: String, host: String, port: Int) -> String? {
        if control.isEmpty || control == "*" { return nil }
        let authority = port == 554 ? host : "\(host):\(port)"
        if control.lowercased().hasPrefix("rtsp://") { return control }
        if control.hasPrefix("/") { return "rtsp://\(authority)\(control)" }
        let baseTrimmed = base.hasSuffix("/") ? String(base.dropLast()) : base
        let controlTrimmed = control.hasPrefix("/") ? String(control.dropFirst()) : control
        return baseTrimmed + "/" + controlTrimmed
    }

    private static func match(_ pattern: String, _ string: String, caseInsensitive: Bool = false) -> [String?]? {
        let options: NSRegularExpression.Options = caseInsensitive ? [.caseInsensitive] : []
        guard let regex = try? NSRegularExpression(pattern: pattern, options: options) else { return nil }
        let ns = string as NSString
        let full = NSRange(location: 0, length: ns.length)
        guard let result = regex.firstMatch(in: string, options: [], range: full) else { return nil }
        return (0..<result.numberOfRanges).map { index in
            let range = result.range(at: index)
            return range.location == NSNotFound ? nil : ns.substring(with: range)
        }
    }
}
