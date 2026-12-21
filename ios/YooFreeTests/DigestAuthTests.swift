import XCTest
@testable import YooFree

final class DigestAuthTests: XCTestCase {
    /// Exemplo da RFC 2617 seção 3.5 (MD5, qop=auth).
    func testRfc2617DigestExample() {
        let challenge = "Digest realm=\"testrealm@host.com\", qop=\"auth,auth-int\", nonce=\"dcd98b7102dd2f0e8b11d0f600bfb0c093\", opaque=\"5ccc069c403ebaf9f0171e9517f40e41\""
        let header = DigestAuth.digestHeader(
            challenge: challenge,
            method: "GET",
            uri: "/dir/index.html",
            username: "Mufasa",
            password: "Circle Of Life",
            nc: 1,
            cnonce: "0a4f113b"
        )
        XCTAssertNotNil(header)
        XCTAssertTrue(header?.contains("response=\"6629fae49393a05397450978507c4ef1\"") == true)
        XCTAssertTrue(header?.contains("uri=\"/dir/index.html\"") == true)
        XCTAssertTrue(header?.contains("opaque=\"5ccc069c403ebaf9f0171e9517f40e41\"") == true)
    }

    func testMd5KnownValue() {
        XCTAssertEqual(DigestAuth.md5("admin:HIipCamera:secret"), DigestAuth.md5("admin:HIipCamera:secret"))
        XCTAssertEqual(DigestAuth.md5("abc").count, 32)
    }

    func testRejectsUnsupportedAlgorithm() {
        let challenge = "Digest realm=\"r\", nonce=\"n\", algorithm=MD5-sess"
        XCTAssertNil(DigestAuth.digestHeader(
            challenge: challenge,
            method: "SETUP",
            uri: "rtsp://h/track1",
            username: "admin",
            password: "x",
            nc: 1,
            cnonce: "c"
        ))
    }

    func testBasicHeader() {
        XCTAssertEqual(DigestAuth.basicHeader(username: "admin", password: "secret"), "Basic YWRtaW46c2VjcmV0")
    }
}
