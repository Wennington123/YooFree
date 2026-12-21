import SwiftUI

/// Tela mínima do walking skeleton: valida o endereço da câmera com o mesmo
/// parser do Android. O player RTSP/HEVC entra nas próximas etapas.
struct HomeView: View {
    @State private var address = ""

    private var parsed: NetAddress? {
        NetAddress.parse(address)
    }

    private var trimmedAddress: String {
        address.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        NavigationView {
            Form {
                Section {
                    TextField("192.168.1.50 ou rtsp://...", text: $address)
                        .textInputAutocapitalization(.never)
                        .disableAutocorrection(true)
                        .keyboardType(.URL)
                } header: {
                    Text("Câmera")
                } footer: {
                    footer
                }
            }
            .navigationTitle("YooFree")
        }
        .navigationViewStyle(.stack)
    }

    @ViewBuilder
    private var footer: some View {
        if let parsed {
            Text("Endereço válido: \(parsed.display)\(parsed.path.map { "/\($0)" } ?? "")")
        } else if !trimmedAddress.isEmpty {
            Text("Endereço inválido")
        } else {
            Text("iOS em desenvolvimento: o vídeo ao vivo chega na próxima etapa.")
        }
    }
}

struct HomeView_Previews: PreviewProvider {
    static var previews: some View {
        HomeView()
    }
}
