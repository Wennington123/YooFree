import SwiftUI
import AVFoundation
import CoreMedia

/// Dono da AVSampleBufferDisplayLayer. Recebe os sample buffers do
/// CameraSession e entrega na main thread (a layer é UIKit).
final class VideoRenderer {
    private weak var layer: AVSampleBufferDisplayLayer?
    private let lock = NSLock()
    private var renderingNotified = false
    var onFirstFrame: (() -> Void)?

    func attach(_ layer: AVSampleBufferDisplayLayer) {
        lock.lock()
        self.layer = layer
        lock.unlock()
        DispatchQueue.main.async {
            layer.videoGravity = .resizeAspect
        }
    }

    func detach() {
        lock.lock()
        layer = nil
        lock.unlock()
    }

    func reset() {
        renderingNotified = false
        DispatchQueue.main.async { [weak self] in
            self?.layer?.flush()
        }
    }

    func enqueue(_ sampleBuffer: CMSampleBuffer) {
        DispatchQueue.main.async { [weak self] in
            guard let self, let layer = self.currentLayer() else { return }
            if layer.status == .failed {
                layer.flush()
            }
            guard layer.isReadyForMoreMediaData else { return }
            layer.enqueue(sampleBuffer)
            if layer.status == .rendering && !self.renderingNotified {
                self.renderingNotified = true
                self.onFirstFrame?()
            }
        }
    }

    private func currentLayer() -> AVSampleBufferDisplayLayer? {
        lock.lock()
        defer { lock.unlock() }
        return layer
    }
}

final class VideoDisplayUIView: UIView {
    override class var layerClass: AnyClass { AVSampleBufferDisplayLayer.self }

    var displayLayer: AVSampleBufferDisplayLayer {
        layer as! AVSampleBufferDisplayLayer
    }
}

struct VideoSurfaceView: UIViewRepresentable {
    let renderer: VideoRenderer

    func makeUIView(context: Context) -> VideoDisplayUIView {
        let view = VideoDisplayUIView()
        view.backgroundColor = .black
        view.displayLayer.videoGravity = .resizeAspect
        renderer.attach(view.displayLayer)
        return view
    }

    func updateUIView(_ uiView: VideoDisplayUIView, context: Context) {
        renderer.attach(uiView.displayLayer)
    }
}
