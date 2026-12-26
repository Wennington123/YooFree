import Foundation
import CryptoKit

/// Helpers de autenticação HTTP (Digest MD5 e Basic) usados no RTSP e no ONVIF.
enum DigestAuth {
    static func md5(_ string: String) -> String {
        let digest = Insecure.MD5.hash(data: Data(string.utf8))
        return digest.map { String(format: "%02x", $0) }.joined()
    }

    /// Extrai um parâmetro `chave="valor"` ou `chave=valor` do desafio.
    static func value(_ key: String, in challenge: String) -> String? {
        let pattern = "(?i)(?:^|[,\\s])\(key)\\s*=\\s*(\"([^\"]*)\"|([^,\\s]+))"
        guard let regex = try? NSRegularExpression(pattern: pattern),
              let result = regex.firstMatch(in: challenge, options: [], range: NSRange(location: 0, length: (challenge as NSString).length))
        else { return nil }
        let ns = challenge as NSString
        let quoted = result.range(at: 2)
        if quoted.location != NSNotFound {
            let value = ns.substring(with: quoted)
            return value.isEmpty ? ns.substring(with: result.range(at: 3)) : value
        }
        let plain = result.range(at: 3)
        return plain.location == NSNotFound ? nil : ns.substring(with: plain)
    }

    /// Monta o header `Authorization: Digest ...` para um método/URI.
    /// Retorna nil se o desafio não for Digest MD5 suportado.
    static func digestHeader(
        challenge: String,
        method: String,
        uri: String,
        username: String,
        password: String,
        nc: Int,
        cnonce: String
    ) -> String? {
        let algorithm = value("algorithm", in: challenge) ?? "MD5"
        if algorithm.uppercased() != "MD5" { return nil } // MD5-sess: fora do escopo
        guard let realm = value("realm", in: challenge) else { return nil }
        guard let nonce = value("nonce", in: challenge) else { return nil }
        let qop = value("qop", in: challenge)?
            .split(separator: ",")
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .first { $0.lowercased() == "auth" } ?? ""
        let opaque = value("opaque", in: challenge)

        let ha1 = md5("\(username):\(realm):\(password)")
        let ha2 = md5("\(method.uppercased()):\(uri)")
        let ncString = String(format: "%08x", nc)
        let response: String
        if qop.isEmpty {
            response = md5("\(ha1):\(nonce):\(ha2)")
        } else {
            response = md5("\(ha1):\(nonce):\(ncString):\(cnonce):\(qop):\(ha2)")
        }

        var header = "Digest "
        header += "username=\"\(username)\", "
        header += "realm=\"\(realm)\", "
        header += "nonce=\"\(nonce)\", "
        header += "uri=\"\(uri)\", "
        header += "response=\"\(response)\", "
        header += "algorithm=MD5"
        if !qop.isEmpty {
            header += ", qop=auth, nc=\(ncString), cnonce=\"\(cnonce)\""
        }
        if let opaque {
            header += ", opaque=\"\(opaque)\""
        }
        return header
    }

    static func basicHeader(username: String, password: String) -> String {
        let token = Data("\(username):\(password)".utf8).base64EncodedString()
        return "Basic \(token)"
    }

    static func randomCnonce() -> String {
        var bytes = [UInt8](repeating: 0, count: 8)
        for i in bytes.indices { bytes[i] = UInt8.random(in: 0...255) }
        return bytes.map { String(format: "%02x", $0) }.joined()
    }
}
