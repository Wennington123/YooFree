import SwiftUI
import UIKit

struct ConnectScreen: View {
    @EnvironmentObject var controller: CameraController
    @EnvironmentObject var settings: AppSettings
    @State private var showSettings = false

    var body: some View {
        NavigationView {
            Form {
                Section {
                    TextField(L10n.t("hint_camera_ip"), text: $controller.host)
                        .textInputAutocapitalization(.never)
                        .disableAutocorrection(true)
                        .keyboardType(.URL)
                    SecureField(L10n.t("label_rtsp_password"), text: $controller.password)
                } header: {
                    Text(L10n.t("label_camera_ip"))
                } footer: {
                    Text(L10n.t("help_rtsp_password"))
                }

                Section {
                    Button(action: { controller.scanNetwork() }) {
                        HStack {
                            Image(systemName: controller.scanning ? "stop.circle" : "magnifyingglass")
                            Text(controller.scanning ? L10n.t("action_stop_search") : L10n.t("action_search"))
                            if controller.scanning {
                                Spacer()
                                ProgressView()
                            }
                        }
                    }
                    ForEach(controller.foundHosts, id: \.self) { ip in
                        Button(action: { controller.host = ip }) {
                            HStack {
                                Image(systemName: "video")
                                Text(L10n.f("action_camera_at", ip))
                            }
                        }
                    }
                } header: {
                    Text(L10n.t("action_search"))
                }

                if controller.batteryHint {
                    Section {
                        VStack(alignment: .leading, spacing: 6) {
                            Text(L10n.t("battery_hint_title")).font(.headline)
                            Text(L10n.t("battery_hint_body")).font(.footnote)
                        }
                        Button(L10n.t("battery_hint_action")) { controller.dismissBatteryHint() }
                    }
                }

                Section {
                    Button(action: { controller.toggleConnection() }) {
                        HStack {
                            Image(systemName: "play.circle.fill")
                            Text(L10n.t("action_connect")).bold()
                        }
                    }
                }

                Section {
                    HStack(alignment: .top, spacing: 8) {
                        Circle()
                            .fill(controller.status.hasPrefix(L10n.t("status_error_prefix")) ? Color.red : Color.accentColor)
                            .frame(width: 8, height: 8)
                            .padding(.top, 5)
                        Text(controller.status).font(.footnote)
                    }
                }
            }
            .navigationTitle("YooFree")
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button(action: { showSettings = true }) {
                        Image(systemName: "gearshape")
                    }
                    .accessibilityLabel(L10n.t("desc_settings"))
                }
            }
            .sheet(isPresented: $showSettings) {
                SettingsView()
            }
        }
        .navigationViewStyle(.stack)
    }
}
