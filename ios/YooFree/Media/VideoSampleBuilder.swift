import Foundation
import CoreMedia

/// Monta `CMFormatDescription` e `CMSampleBuffer` (H.264/HEVC, length-prefixed)
/// para o renderer (AVSampleBufferDisplayLayer) e para o gravador (AVAssetWriter).
final class VideoSampleBuilder {
    private(set) var avc = false
    private(set) var sps: Data?
    private(set) var pps: Data?
    private(set) var vps: Data?
    private var format: CMFormatDescription?

    var hasCompleteCSD: Bool {
        if avc { return sps != nil && pps != nil }
        return vps != nil && sps != nil && pps != nil
    }

    func configure(avc: Bool, sps: Data?, pps: Data?, vps: Data?) {
        var changed = self.avc != avc
        if self.avc != avc {
            self.avc = avc
            self.sps = nil
            self.pps = nil
            self.vps = nil
            format = nil
        }
        if let sps, sps != self.sps { self.sps = sps; changed = true }
        if let pps, pps != self.pps { self.pps = pps; changed = true }
        if let vps, vps != self.vps { self.vps = vps; changed = true }
        if changed { format = nil }
    }

    func setCodec(avc: Bool) {
        if self.avc != avc {
            self.avc = avc
            sps = nil
            pps = nil
            vps = nil
            format = nil
        }
    }

    /// Extrai VPS/SPS/PPS dos NALs do access unit. Retorna true se achou CSD novo.
    @discardableResult
    func updateParameterSets(from nals: [Data]) -> Bool {
        var changed = false
        for nal in nals where nal.count >= 2 {
            if avc {
                switch nal[nal.startIndex] & 0x1F {
                case 7:
                    if sps != nal { sps = nal; changed = true }
                case 8:
                    if pps != nal { pps = nal; changed = true }
                default:
                    break
                }
            } else {
                let type = (nal[nal.startIndex] >> 1) & 0x3F
                switch type {
                case 32:
                    if vps != nal { vps = nal; changed = true }
                case 33:
                    if sps != nal { sps = nal; changed = true }
                case 34:
                    if pps != nal { pps = nal; changed = true }
                default:
                    break
                }
            }
        }
        if changed { format = nil }
        return changed
    }

    static func isKeyframe(nals: [Data], avc: Bool) -> Bool {
        for nal in nals where nal.count >= 2 {
            if avc {
                if (nal[nal.startIndex] & 0x1F) == 5 { return true }
            } else {
                let type = (nal[nal.startIndex] >> 1) & 0x3F
                if (16...21).contains(type) { return true }
            }
        }
        return false
    }

    private func isParameterSet(_ nal: Data) -> Bool {
        guard let first = nal.first else { return false }
        if avc {
            let type = first & 0x1F
            return type == 7 || type == 8 || type == 9
        }
        let type = (first >> 1) & 0x3F
        return type == 32 || type == 33 || type == 34
    }

    /// Formato (avcC/hvcC) a partir dos parâmetros; cacheado até o CSD mudar.
    func makeFormatDescription() -> CMFormatDescription? {
        if let format { return format }
        let created: CMFormatDescription?
        if avc {
            guard let sps, let pps else { return nil }
            created = Self.makeAVCFormat(sps: sps, pps: pps)
        } else {
            guard let vps, let sps, let pps else { return nil }
            created = Self.makeHEVCFormat(vps: vps, sps: sps, pps: pps)
        }
        format = created
        return created
    }

    static func makeAVCFormat(sps: Data, pps: Data) -> CMFormatDescription? {
        var fmt: CMFormatDescription?
        let spsCount = sps.count
        let ppsCount = pps.count
        let status: OSStatus = sps.withUnsafeBytes { spsRaw in
            pps.withUnsafeBytes { ppsRaw in
                guard let spsPtr = spsRaw.bindMemory(to: UInt8.self).baseAddress,
                      let ppsPtr = ppsRaw.bindMemory(to: UInt8.self).baseAddress else { return -1 }
                var pointers: [UnsafePointer<UInt8>] = [spsPtr, ppsPtr]
                var sizes: [Int] = [spsCount, ppsCount]
                return CMVideoFormatDescriptionCreateFromH264ParameterSets(
                    allocator: kCFAllocatorDefault,
                    parameterSetCount: 2,
                    parameterSetPointers: &pointers,
                    parameterSetSizes: &sizes,
                    nalUnitHeaderLength: 4,
                    formatDescriptionOut: &fmt
                )
            }
        }
        return status == noErr ? fmt : nil
    }

    static func makeHEVCFormat(vps: Data, sps: Data, pps: Data) -> CMFormatDescription? {
        var fmt: CMFormatDescription?
        let vpsCount = vps.count
        let spsCount = sps.count
        let ppsCount = pps.count
        let status: OSStatus = vps.withUnsafeBytes { vpsRaw in
            sps.withUnsafeBytes { spsRaw in
                pps.withUnsafeBytes { ppsRaw in
                    guard let vpsPtr = vpsRaw.bindMemory(to: UInt8.self).baseAddress,
                          let spsPtr = spsRaw.bindMemory(to: UInt8.self).baseAddress,
                          let ppsPtr = ppsRaw.bindMemory(to: UInt8.self).baseAddress else { return -1 }
                    var pointers: [UnsafePointer<UInt8>] = [vpsPtr, spsPtr, ppsPtr]
                    var sizes: [Int] = [vpsCount, spsCount, ppsCount]
                    return CMVideoFormatDescriptionCreateFromHEVCParameterSets(
                        allocator: kCFAllocatorDefault,
                        parameterSetCount: 3,
                        parameterSetPointers: &pointers,
                        parameterSetSizes: &sizes,
                        nalUnitHeaderLength: 4,
                        extensions: nil,
                        formatDescriptionOut: &fmt
                    )
                }
            }
        }
        return status == noErr ? fmt : nil
    }

    /// Monta um sample buffer com os NALs em length-prefixed (sem os parâmetros,
    /// que vão no avcC/hvcC). Retorna nil se não houver dados ou CSD.
    func makeSampleBuffer(nals: [Data], ptsUs: Int64) -> CMSampleBuffer? {
        guard let format = makeFormatDescription() else { return nil }
        var data = Data()
        for nal in nals where nal.count >= 2 {
            if isParameterSet(nal) { continue }
            var len = UInt32(nal.count).bigEndian
            withUnsafeBytes(of: &len) { data.append(contentsOf: $0) }
            data.append(nal)
        }
        if data.isEmpty { return nil }
        let dataCount = data.count

        var blockBuffer: CMBlockBuffer?
        let blockStatus = CMBlockBufferCreateWithMemoryBlock(
            allocator: kCFAllocatorDefault,
            memoryBlock: nil,
            blockLength: dataCount,
            blockAllocator: kCFAllocatorDefault,
            customBlockSource: nil,
            offsetToData: 0,
            dataLength: dataCount,
            flags: 0,
            blockBufferOut: &blockBuffer
        )
        guard blockStatus == kCMBlockBufferNoErr, let block = blockBuffer else { return nil }

        let copyStatus: OSStatus = data.withUnsafeBytes { raw in
            guard let base = raw.baseAddress else { return -1 }
            return CMBlockBufferReplaceDataBytes(
                with: base,
                blockBuffer: block,
                offsetIntoDestination: 0,
                dataLength: dataCount
            )
        }
        guard copyStatus == kCMBlockBufferNoErr else { return nil }

        var sampleBuffer: CMSampleBuffer?
        var timing = CMSampleTimingInfo(
            duration: CMTime(value: 1, timescale: 30),
            presentationTimeStamp: CMTime(value: ptsUs, timescale: 1_000_000),
            decodeTimeStamp: .invalid
        )
        var sampleSize = dataCount
        let createStatus = CMSampleBufferCreateReady(
            allocator: kCFAllocatorDefault,
            dataBuffer: block,
            formatDescription: format,
            sampleCount: 1,
            sampleTimingEntryCount: 1,
            sampleTimingArray: &timing,
            sampleSizeEntryCount: 1,
            sampleSizeArray: &sampleSize,
            sampleBufferOut: &sampleBuffer
        )
        guard createStatus == noErr, let sample = sampleBuffer else { return nil }
        CMSetAttachment(
            sample,
            key: kCMSampleAttachmentKey_DisplayImmediately,
            value: kCFBooleanTrue,
            attachmentMode: kCMAttachmentMode_ShouldPropagate
        )
        return sample
    }
}
