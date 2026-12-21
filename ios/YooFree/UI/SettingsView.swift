import SwiftUI

struct SettingsView: View {
    @EnvironmentObject var controller: CameraController
    @EnvironmentObject var settings: AppSettings
    @Environment(\.presentationMode) private var presentationMode
    @State private var copied = false

    private var version: String {
        let v = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "?"
        let b = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "?"
        return "\(v) (\(b))"
    }

    var body: some View {
        NavigationView {
            Form {
                Section {
                    Picker(L10n.t("theme_title"), selection: $settings.themeMode) {
                        Text(L10n.t("theme_system")).tag(ThemeMode.system)
                        Text(L10n.t("theme_light")).tag(ThemeMode.light)
                        Text(L10n.t("theme_dark")).tag(ThemeMode.dark)
                    }
                } header: {
                    Text(L10n.t("settings_title"))
                }

                Section {
                    Toggle(L10n.t("ptz_invert_title"), isOn: $settings.ptzInvert)
                    Picker(L10n.t("ptz_mode_title"), selection: $settings.ptzMode) {
                        Text(L10n.t("ptz_mode_auto")).tag("auto")
                        Text(L10n.t("ptz_mode_rtsp")).tag("rtsp")
                        Text(L10n.t("ptz_mode_onvif")).tag("onvif")
                    }
                } footer: {
                    Text(L10n.t("ptz_mode_desc"))
                }

                Section {
                    DisclosureGroup(L10n.t("glossary_title")) {
                        glossaryRow("RTSP", L10n.t("glossary_rtsp"))
                        glossaryRow("RTP", L10n.t("glossary_rtp"))
                        glossaryRow("HEVC / H.264", L10n.t("glossary_hevc"))
                        glossaryRow("G.711", L10n.t("glossary_g711"))
                        glossaryRow("PTZ", L10n.t("glossary_ptz"))
                        glossaryRow("ONVIF", L10n.t("glossary_onvif"))
                        glossaryRow("SDP", L10n.t("glossary_sdp"))
                        glossaryRow("Digest", L10n.t("glossary_digest"))
                        glossaryRow("IDR", L10n.t("glossary_idr"))
                        glossaryRow("VPN", L10n.t("glossary_vpn"))
                    }
                }

                Section {
                    Text(L10n.t("diagnostics_body")).font(.footnote)
                    Button(action: {
                        controller.copyReport()
                        copied = true
                    }) {
                        HStack {
                            Image(systemName: "doc.on.doc")
                            Text(L10n.t("action_copy_report"))
                            Spacer()
                            if copied { Text(L10n.t("report_copied")).font(.caption).foregroundColor(.secondary) }
                        }
                    }
                    Button(action: { controller.openReportIssue() }) {
                        HStack {
                            Image(systemName: "exclamationmark.bubble")
                            Text(L10n.t("action_send_report"))
                        }
                    }
                } header: {
                    Text(L10n.t("diagnostics_title"))
                }

                Section {
                    Text(L10n.t("support_body")).font(.footnote)
                    Link(L10n.t("support_kofi"), destination: URL(string: "https://ko-fi.com/wenningtondaquino")!)
                    Link(L10n.t("link_site"), destination: URL(string: "https://yoofree.qd.je/")!)
                    Link(L10n.t("link_source"), destination: URL(string: "https://github.com/Wennington123/YooFree")!)
                } header: {
                    Text(L10n.t("support_title"))
                }

                Section {
                    Text(L10n.f("version_line", version))
                    Text(L10n.t("license_line")).font(.footnote).foregroundColor(.secondary)
                }
            }
            .navigationTitle(L10n.t("settings_title"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button(L10n.t("action_done")) { presentationMode.wrappedValue.dismiss() }
                }
            }
        }
        .navigationViewStyle(.stack)
    }

    private func glossaryRow(_ title: String, _ body: String) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title).font(.caption.bold())
            Text(body).font(.caption).foregroundColor(.secondary)
        }
        .padding(.vertical, 2)
    }
}
