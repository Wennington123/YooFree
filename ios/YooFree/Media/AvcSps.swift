import Foundation

/// Dimensões do H.264 a partir do SPS (ITU-T H.264 7.3.2.1.1).
/// Se o SPS não puder ser lido, devolve nil e o chamador usa o default.
func avcDimensions(_ sps: Data) -> (width: Int, height: Int)? {
    let bytes = [UInt8](sps)
    if bytes.count < 4 { return nil }
    do {
        let rbsp = unescape(bytes)
        let r = Bits(data: rbsp)
        try r.skip(8) // NAL header
        let profile = try r.u(8)
        try r.skip(8) // constraint flags
        try r.skip(8) // level_idc
        _ = try r.ue() // seq_parameter_set_id
        var chromaFormat = 1
        let highProfiles: Set<Int> = [100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135]
        if highProfiles.contains(profile) {
            chromaFormat = try r.ue()
            if chromaFormat == 3 { try r.skip(1) } // separate_colour_plane_flag
            _ = try r.ue() // bit_depth_luma_minus8
            _ = try r.ue() // bit_depth_chroma_minus8
            try r.skip(1) // qpprime_y_zero_transform_bypass_flag
            if try r.u(1) == 1 { return nil } // scaling matrix: raro, cai no default
        }
        _ = try r.ue() // log2_max_frame_num_minus4
        let pocType = try r.ue()
        switch pocType {
        case 0:
            _ = try r.ue() // log2_max_pic_order_cnt_lsb_minus4
        case 1:
            try r.skip(1) // delta_pic_order_always_zero_flag
            _ = try r.se() // offset_for_non_ref_pic
            _ = try r.se() // offset_for_top_to_bottom_field
            let cycle = try r.ue()
            for _ in 0..<cycle { _ = try r.se() }
        default:
            break
        }
        _ = try r.ue() // max_num_ref_frames
        try r.skip(1) // gaps_in_frame_num_value_allowed_flag
        let widthMbs = try r.ue() + 1
        let heightMapUnits = try r.ue() + 1
        let frameMbsOnly = try r.u(1)
        if frameMbsOnly == 0 { try r.skip(1) } // mb_adaptive_frame_field_flag
        try r.skip(1) // direct_8x8_inference_flag
        var cropLeft = 0
        var cropRight = 0
        var cropTop = 0
        var cropBottom = 0
        if try r.u(1) == 1 {
            cropLeft = try r.ue()
            cropRight = try r.ue()
            cropTop = try r.ue()
            cropBottom = try r.ue()
        }
        let subWidthC = chromaFormat == 3 ? 1 : 2
        let subHeightC = chromaFormat == 1 ? 2 : 1
        let width = widthMbs * 16 - (cropLeft + cropRight) * subWidthC
        let height = (2 - frameMbsOnly) * heightMapUnits * 16 - (cropTop + cropBottom) * subHeightC
        if width > 0 && height > 0 { return (width, height) }
        return nil
    } catch {
        return nil
    }
}

private func unescape(_ nal: [UInt8]) -> [UInt8] {
    var out = [UInt8]()
    out.reserveCapacity(nal.count)
    var zeros = 0
    for b in nal {
        if zeros >= 2 && b == 0x03 {
            zeros = 0
            continue
        }
        out.append(b)
        zeros = b == 0 ? zeros + 1 : 0
    }
    return out
}

private struct BitsError: Error {}

private final class Bits {
    private let data: [UInt8]
    private var pos = 0

    init(data: [UInt8]) {
        self.data = data
    }

    func u(_ n: Int) throws -> Int {
        var v = 0
        for _ in 0..<n {
            v = (v << 1) | (try bit())
        }
        return v
    }

    func skip(_ n: Int) throws {
        pos += n
    }

    private func bit() throws -> Int {
        let byteIndex = pos >> 3
        let byte = byteIndex < data.count ? Int(data[byteIndex]) : 0
        let b = (byte >> (7 - (pos & 7))) & 1
        pos += 1
        return b
    }

    /// Exp-Golomb sem sinal.
    func ue() throws -> Int {
        var zeros = 0
        while try bit() == 0 {
            zeros += 1
            if zeros > 31 { throw BitsError() }
        }
        var v = 0
        for _ in 0..<zeros {
            v = (v << 1) | (try bit())
        }
        return (1 << zeros) - 1 + v
    }

    /// Exp-Golomb com sinal.
    func se() throws -> Int {
        let k = try ue()
        return k % 2 == 1 ? (k + 1) / 2 : -(k / 2)
    }
}
