import XCTest
@testable import YooFree

final class NetAddressTests: XCTestCase {
    func testPlainIPUsesDefaultPort() {
        XCTAssertEqual(NetAddress.parse("192.168.1.2"), NetAddress(host: "192.168.1.2", port: 554))
    }

    func testIPWithPort() {
        XCTAssertEqual(NetAddress.parse("192.168.1.2:8554"), NetAddress(host: "192.168.1.2", port: 8554))
        XCTAssertEqual(NetAddress.parse(" 192.168.1.2:10554 "), NetAddress(host: "192.168.1.2", port: 10554))
    }

    func testOkamFullURL() {
        let expected = NetAddress(
            host: "192.168.1.50",
            port: 10554,
            username: "admin",
            password: "secret",
            path: "tcp/av0_0"
        )
        XCTAssertEqual(NetAddress.parse("rtsp://admin:secret@192.168.1.50:10554/tcp/av0_0"), expected)
    }

    func testHostnameAccepted() {
        XCTAssertEqual(NetAddress.parse("camera.local"), NetAddress(host: "camera.local", port: 554))
        XCTAssertEqual(
            NetAddress.parse("rtsp://camera.local:554/onvif1"),
            NetAddress(host: "camera.local", port: 554, path: "onvif1")
        )
    }

    func testInvalidInputsRejected() {
        XCTAssertNil(NetAddress.parse(""))
        XCTAssertNil(NetAddress.parse("host:0"))
        XCTAssertNil(NetAddress.parse("1.2.3.4:99999"))
        XCTAssertNil(NetAddress.parse("1.2.3.4:554 5.6.7.8:554"))
        XCTAssertNil(NetAddress.parse("192.168.1.2:554192.168.1.2"))
        XCTAssertNil(NetAddress.parse("999.1.1.1"))
        XCTAssertNil(NetAddress.parse("192.168.1.2/foo"))
        XCTAssertNil(NetAddress.parse("rtsp://host:bad/path"))
    }
}
