import SwiftUI

@main
struct YooFreeApp: App {
    @StateObject private var settings: AppSettings
    @StateObject private var controller: CameraController

    init() {
        let settings = AppSettings()
        _settings = StateObject(wrappedValue: settings)
        _controller = StateObject(wrappedValue: CameraController(settings: settings))
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(settings)
                .environmentObject(controller)
        }
    }
}

struct RootView: View {
    @EnvironmentObject var controller: CameraController
    @EnvironmentObject var settings: AppSettings
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        Group {
            if controller.connected {
                LiveScreen()
            } else {
                ConnectScreen()
            }
        }
        .preferredColorScheme(settings.themeMode.colorScheme)
        .onChange(of: scenePhase) { phase in
            controller.setAppForeground(phase == .active)
        }
        .onChange(of: controller.connected) { connected in
            UIApplication.shared.isIdleTimerDisabled = connected
        }
    }
}
