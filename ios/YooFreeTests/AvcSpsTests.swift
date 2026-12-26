import XCTest
@testable import YooFree

final class AvcSpsTests: XCTestCase {
    func testBaseline720pSpsHasRealWidthAndHeight() {
        // SPS de um stream H.264 1280x720 (baseline) gerado com x264.
        let sps = Data(base64Encoded: "Z0LAH9kAUAW7ARAAAAMAEAAAAwMo8YMkgA==")!
        let dims = avcDimensions(sps)
        XCTAssertEqual(dims?.width, 1280)
        XCTAssertEqual(dims?.height, 720)
    }

    func testInvalidSpsDoesNotCrash() {
        XCTAssertNil(avcDimensions(Data([0x67, 0x42])))
    }
}
