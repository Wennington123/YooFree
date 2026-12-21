import Foundation
import AVFoundation
import CoreMedia

/// Gravador MP4 local (uma faixa de vídeo, passthrough: não re-encoda).
/// Usa AVAssetWriter com os sample buffers já montados pelo VideoSampleBuilder;
/// grava a partir do primeiro keyframe (IDR) para o arquivo começar limpo.
final class Mp4Recorder {
    let url: URL
    private let writer: AVAssetWriter
    private let input: AVAssetWriterInput
    private let builder = VideoSampleBuilder()
    private let lock = NSLock()
    private var awaitingKeyframe = true
    private var closed = false
    private(set) var sampleCount = 0

    init(url: URL, avc: Bool, sps: Data, pps: Data, vps: Data?) throws {
        self.url = url
        builder.configure(avc: avc, sps: sps, pps: pps, vps: vps)
        guard let format = builder.makeFormatDescription() else {
            throw NSError(domain: "YooFree.Mp4Recorder", code: 1, userInfo: [
                NSLocalizedDescriptionKey: "CSD inválido para gravação",
            ])
        }
        let writer = try AVAssetWriter(outputURL: url, fileType: .mp4)
        let input = AVAssetWriterInput(mediaType: .video, outputSettings: nil, sourceFormatHint: format)
        input.expectsMediaDataInRealTime = true
        if writer.canAdd(input) {
            writer.add(input)
        }
        self.writer = writer
        self.input = input
        guard writer.startWriting() else {
            throw writer.error ?? NSError(domain: "YooFree.Mp4Recorder", code: 2)
        }
        writer.startSession(atSourceTime: .zero)
    }

    /// Chamado quando a sessão reconecta: espera o próximo IDR para continuar.
    func waitForNextKeyframe() {
        lock.lock()
        awaitingKeyframe = true
        lock.unlock()
    }

    @discardableResult
    func addAccessUnit(nals: [Data], ptsUs: Int64) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        if closed { return false }
        let key = VideoSampleBuilder.isKeyframe(nals: nals, avc: builder.avc)
        if awaitingKeyframe {
            if !key { return false }
            awaitingKeyframe = false
        }
        if !input.isReadyForMoreMediaData { return false }
        guard let sample = builder.makeSampleBuffer(nals: nals, ptsUs: ptsUs) else { return false }
        if input.append(sample) {
            sampleCount += 1
            return true
        }
        return false
    }

    /// Fecha o arquivo; chama o completion na main thread com a mensagem de
    /// erro (nil = sucesso).
    func stop(completion: @escaping (String?) -> Void) {
        lock.lock()
        if closed {
            lock.unlock()
            DispatchQueue.main.async { completion(nil) }
            return
        }
        closed = true
        lock.unlock()
        input.markAsFinished()
        let writer = self.writer
        writer.finishWriting { [weak self] in
            let error: String?
            if writer.status == .failed {
                error = writer.error?.localizedDescription ?? "finishWriting falhou"
            } else {
                error = nil
            }
            _ = self
            DispatchQueue.main.async { completion(error) }
        }
    }

    var fileBytes: Int64 {
        let attrs = try? FileManager.default.attributesOfItem(atPath: url.path)
        return (attrs?[.size] as? NSNumber)?.int64Value ?? 0
    }
}
