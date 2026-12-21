import SwiftUI
import Combine

enum ThemeMode: String, CaseIterable {
    case system
    case light
    case dark

    var colorScheme: ColorScheme? {
        switch self {
        case .system: return nil
        case .light: return .light
        case .dark: return .dark
        }
    }
}

/// Preferências persistidas em UserDefaults. A senha nunca é salva.
final class AppSettings: ObservableObject {
    @Published var themeMode: ThemeMode {
        didSet { defaults.set(themeMode.rawValue, forKey: Keys.theme) }
    }
    @Published var ptzInvert: Bool {
        didSet { defaults.set(ptzInvert, forKey: Keys.ptzInvert) }
    }
    @Published var ptzMode: String {
        didSet { defaults.set(ptzMode, forKey: Keys.ptzMode) }
    }
    @Published var lastAddress: String {
        didSet { defaults.set(lastAddress, forKey: Keys.lastAddress) }
    }

    private let defaults: UserDefaults

    private enum Keys {
        static let theme = "yoofree.theme"
        static let ptzInvert = "yoofree.ptzInvert"
        static let ptzMode = "yoofree.ptzMode"
        static let lastAddress = "yoofree.lastAddress"
    }

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        let themeRaw = defaults.string(forKey: Keys.theme) ?? ThemeMode.system.rawValue
        themeMode = ThemeMode(rawValue: themeRaw) ?? .system
        ptzInvert = defaults.bool(forKey: Keys.ptzInvert)
        let mode = defaults.string(forKey: Keys.ptzMode) ?? "auto"
        ptzMode = ["auto", "rtsp", "onvif"].contains(mode) ? mode : "auto"
        lastAddress = defaults.string(forKey: Keys.lastAddress) ?? ""
    }
}
