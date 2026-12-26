import SwiftUI

struct LiveScreen: View {
    @EnvironmentObject var controller: CameraController
    @State private var showSettings = false
    @State private var hudVisible = true
    @State private var hideWork: DispatchWorkItem?
    @State private var lastMagnification: CGFloat = 1
    @State private var lastDrag: CGSize = .zero

    var body: some View {
        GeometryReader { geo in
            let landscape = geo.size.width > geo.size.height
            ZStack {
                Color.black.ignoresSafeArea()
                videoArea(geo: geo)
                overlay(geo: geo, landscape: landscape)
            }
            .onAppear {
                controller.setViewSize(geo.size)
                scheduleHide(landscape: landscape)
            }
            .onChange(of: geo.size) { newSize in
                controller.setViewSize(newSize)
            }
            .onChange(of: controller.rotation) { _ in
                controller.setViewSize(geo.size)
            }
        }
        .sheet(isPresented: $showSettings) {
            SettingsView()
        }
        .onDisappear {
            hideWork?.cancel()
        }
    }

    // MARK: - Vídeo + gestos

    private func videoArea(geo: GeometryProxy) -> some View {
        ZStack {
            VideoSurfaceView(renderer: controller.renderer)
                .frame(width: geo.size.width, height: geo.size.height)
                .scaleEffect(controller.zoom)
                .offset(x: controller.offsetX, y: controller.offsetY)
                .rotationEffect(.degrees(Double(controller.rotation)))
        }
        .frame(width: geo.size.width, height: geo.size.height)
        .clipped()
        .contentShape(Rectangle())
        .gesture(
            SimultaneousGesture(
                MagnificationGesture()
                    .onChanged { value in
                        let factor = value / lastMagnification
                        lastMagnification = value
                        let center = controller.viewCenter
                        controller.applyGesture(
                            zoomChange: factor, panX: 0, panY: 0,
                            cx: center.x, cy: center.y
                        )
                        scheduleHide(landscape: geo.size.width > geo.size.height)
                    }
                    .onEnded { _ in lastMagnification = 1 },
                DragGesture(minimumDistance: 5)
                    .onChanged { value in
                        let dx = value.translation.width - lastDrag.width
                        let dy = value.translation.height - lastDrag.height
                        lastDrag = value.translation
                        let center = controller.viewCenter
                        controller.applyGesture(
                            zoomChange: 1, panX: dx, panY: dy,
                            cx: center.x, cy: center.y
                        )
                    }
                    .onEnded { _ in lastDrag = .zero }
            )
        )
        .onTapGesture(count: 2) {
            let center = controller.viewCenter
            controller.onDoubleTap(x: center.x, y: center.y)
        }
        .onTapGesture(count: 1) {
            toggleHud()
        }
        .ignoresSafeArea()
    }

    // MARK: - Overlays

    private func overlay(geo: GeometryProxy, landscape: Bool) -> some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                StatusPill(text: controller.status)
                if controller.streaming {
                    LiveBadge()
                }
                Spacer()
                HStack(spacing: 12) {
                    iconButton(system: controller.audioOn ? "speaker.wave.2.fill" : "speaker.slash.fill",
                               label: controller.audioOn ? L10n.t("desc_audio_off") : L10n.t("desc_audio_on")) {
                        controller.toggleAudio()
                    }
                    Button(action: { controller.toggleRecording() }) {
                        Image(systemName: controller.recording ? "stop.circle.fill" : "record.circle")
                            .font(.system(size: 26))
                            .foregroundColor(controller.recording ? .red : .white)
                    }
                    .accessibilityLabel(controller.recording ? L10n.t("desc_record_stop") : L10n.t("desc_record_start"))
                    iconButton(system: "rotate.right", label: L10n.t("desc_rotate")) {
                        controller.cycleRotation()
                    }
                    iconButton(system: "gearshape", label: L10n.t("desc_settings")) {
                        showSettings = true
                    }
                    iconButton(system: "power", label: L10n.t("action_disconnect")) {
                        controller.toggleConnection()
                    }
                }
            }
            .padding(.horizontal, 14)
            .padding(.top, 8)

            if controller.batteryHint {
                BatteryHintBanner()
                    .padding(.horizontal, 14)
                    .padding(.top, 8)
            }

            Spacer()

            if controller.zoom > 1.01 {
                HStack(spacing: 8) {
                    Text(String(format: "%.1fx", controller.zoom))
                        .font(.caption.monospacedDigit())
                        .foregroundColor(.white)
                        .padding(.horizontal, 8)
                        .padding(.vertical, 4)
                        .background(Color.black.opacity(0.5))
                        .clipShape(Capsule())
                }
                .padding(.bottom, 6)
            }

            controlDock(landscape: landscape)
                .padding(.bottom, landscape ? 10 : 16)
        }
        .opacity(hudVisible ? 1 : 0)
        .animation(.easeInOut(duration: 0.2), value: hudVisible)
    }

    private func iconButton(system: String, label: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: system)
                .font(.system(size: 19, weight: .semibold))
                .foregroundColor(.white)
                .frame(width: 38, height: 38)
                .background(Color.black.opacity(0.45))
                .clipShape(Circle())
        }
        .accessibilityLabel(label)
    }

    private func controlDock(landscape: Bool) -> some View {
        HStack(alignment: .center, spacing: landscape ? 28 : 16) {
            cameraZoomButton(in: false)
            ptzPad
            cameraZoomButton(in: true)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .background(Color.black.opacity(0.4))
        .clipShape(RoundedRectangle(cornerRadius: 24, style: .continuous))
    }

    private var ptzPad: some View {
        VStack(spacing: 4) {
            HoldButton(action: { controller.ptzStart("UP") }, release: { controller.ptzStop("UP") }) {
                Image(systemName: "chevron.up")
            }
            .accessibilityLabel(L10n.t("desc_ptz_up"))
            HStack(spacing: 4) {
                HoldButton(action: { controller.ptzStart("LEFT") }, release: { controller.ptzStop("LEFT") }) {
                    Image(systemName: "chevron.left")
                }
                .accessibilityLabel(L10n.t("desc_ptz_left"))
                Color.clear.frame(width: 44, height: 44)
                HoldButton(action: { controller.ptzStart("RIGHT") }, release: { controller.ptzStop("RIGHT") }) {
                    Image(systemName: "chevron.right")
                }
                .accessibilityLabel(L10n.t("desc_ptz_right"))
            }
            HoldButton(action: { controller.ptzStart("DOWN") }, release: { controller.ptzStop("DOWN") }) {
                Image(systemName: "chevron.down")
            }
            .accessibilityLabel(L10n.t("desc_ptz_down"))
        }
    }

    private func cameraZoomButton(in zoomIn: Bool) -> some View {
        HoldButton(
            action: { controller.cameraZoomStart(zoomIn: zoomIn) },
            release: { controller.cameraZoomStop(zoomIn: zoomIn) }
        ) {
            Image(systemName: zoomIn ? "plus" : "minus")
        }
        .accessibilityLabel(zoomIn ? L10n.t("desc_zoom_in") : L10n.t("desc_zoom_out"))
    }

    private func toggleHud() {
        hudVisible.toggle()
        if hudVisible { scheduleHide(landscape: true) }
    }

    private func scheduleHide(landscape: Bool) {
        hideWork?.cancel()
        guard landscape else {
            hudVisible = true
            return
        }
        hudVisible = true
        let work = DispatchWorkItem {
            withAnimation(.easeInOut(duration: 0.2)) { hudVisible = false }
        }
        hideWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 4.5, execute: work)
    }
}

// MARK: - Componentes

struct StatusPill: View {
    let text: String

    var body: some View {
        Text(text)
            .font(.caption)
            .lineLimit(1)
            .foregroundColor(.white)
            .padding(.horizontal, 10)
            .padding(.vertical, 6)
            .background(Color.black.opacity(0.45))
            .clipShape(Capsule())
    }
}

struct LiveBadge: View {
    var body: some View {
        HStack(spacing: 4) {
            Circle().fill(Color.red).frame(width: 6, height: 6)
            Text(L10n.t("live_badge"))
                .font(.caption2.bold())
                .foregroundColor(.white)
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 4)
        .background(Color.black.opacity(0.45))
        .clipShape(Capsule())
    }
}

struct BatteryHintBanner: View {
    @EnvironmentObject var controller: CameraController

    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "battery.25")
                .foregroundColor(.yellow)
            VStack(alignment: .leading, spacing: 2) {
                Text(L10n.t("battery_hint_title")).font(.footnote.bold())
                Text(L10n.t("battery_hint_body")).font(.caption2)
            }
            Spacer()
            Button(action: { controller.dismissBatteryHint() }) {
                Image(systemName: "xmark")
                    .font(.caption.bold())
            }
        }
        .foregroundColor(.white)
        .padding(10)
        .background(Color.black.opacity(0.55))
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}

struct HoldButton<Label: View>: View {
    let action: () -> Void
    let release: () -> Void
    let label: Label
    @State private var active = false

    init(action: @escaping () -> Void, release: @escaping () -> Void, @ViewBuilder label: () -> Label) {
        self.action = action
        self.release = release
        self.label = label()
    }

    var body: some View {
        label
            .font(.system(size: 20, weight: .semibold))
            .foregroundColor(.white)
            .frame(width: 48, height: 48)
            .background(Color.white.opacity(active ? 0.28 : 0.12))
            .clipShape(Circle())
            .contentShape(Circle())
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { _ in
                        if !active {
                            active = true
                            action()
                        }
                    }
                    .onEnded { _ in
                        if active {
                            active = false
                            release()
                        }
                    }
            )
    }
}
