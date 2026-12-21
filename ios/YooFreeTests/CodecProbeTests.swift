import XCTest
@testable import YooFree

final class CodecProbeTests: XCTestCase {
    func testAvcSpsPpsIdrBecomeAvc() {
        let probe = CodecProbe()
        XCTAssertNil(probe.observe(firstByte: 0x67, length: 40))
        XCTAssertNil(probe.observe(firstByte: 0x68, length: 8))
        XCTAssertEqual(probe.observe(firstByte: 0x65, length: 900), .avc)
        XCTAssertEqual(probe.verdict, .avc)
    }

    func testHevcVpsSpsPpsBecomeHevc() {
        let probe = CodecProbe()
        XCTAssertNil(probe.observe(firstByte: 0x40, length: 30))
        XCTAssertNil(probe.observe(firstByte: 0x42, length: 40))
        XCTAssertEqual(probe.observe(firstByte: 0x44, length: 8), .hevc)
    }

    func testFuAOfH264AndHevcAreDistinguishable() {
        XCTAssertEqual(flush(firstByte: 0x5C, length: 1200), .avc)
        XCTAssertEqual(flush(firstByte: 0x62, length: 1200), .hevc)
    }

    func testSinglePacketAloneDecidesNothing() {
        let probe = CodecProbe()
        XCTAssertNil(probe.observe(firstByte: 0x67, length: 40))
        XCTAssertEqual(probe.verdict, .unknown)
    }

    func testVerdictIsEmittedOnlyOnce() {
        let probe = CodecProbe()
        XCTAssertEqual(flush(firstByte: 0x67, length: 40), .avc)
        XCTAssertNil(probe.observe(firstByte: 0x40, length: 30))
    }

    private func flush(firstByte: UInt8, length: Int) -> CodecProbe.Codec? {
        let probe = CodecProbe()
        var verdict: CodecProbe.Codec?
        for _ in 0..<3 where verdict == nil {
            verdict = probe.observe(firstByte: firstByte, length: length)
        }
        return verdict
    }
}
