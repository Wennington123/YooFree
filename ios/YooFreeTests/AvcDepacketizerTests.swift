import XCTest
@testable import YooFree

final class AvcDepacketizerTests: XCTestCase {
    private let dep = AvcDepacketizer()

    private func fuPayload(start: Bool, end: Bool, nri: UInt8, type: UInt8, data: [UInt8]) -> Data {
        var p = [UInt8](repeating: 0, count: 2 + data.count)
        p[0] = (nri << 5) | 28 // FU-A indicator
        p[1] = (start ? 0x80 : 0) | (end ? 0x40 : 0) | type
        p.replaceSubrange(2..., with: data)
        return Data(p)
    }

    private func stapA(_ nals: [[UInt8]]) -> Data {
        var p: [UInt8] = [24]
        for n in nals {
            p.append(UInt8((n.count >> 8) & 0xFF))
            p.append(UInt8(n.count & 0xFF))
            p.append(contentsOf: n)
        }
        return Data(p)
    }

    private func rtp(_ payload: Data, marker: Bool, ts: UInt32 = 1000) -> AccessUnit? {
        dep.onRtpPayload(payload, marker: marker, ts: ts)
    }

    func testSingleNalWithMarkerBecomesAccessUnit() {
        let nal: [UInt8] = [0x65, 0x0A, 0x0B]
        let au = rtp(Data(nal), marker: true)
        XCTAssertEqual(au?.nals.count, 1)
        XCTAssertEqual(Array(au!.nals[0]), nal)
    }

    func testTwoNalsWithoutMarkerGroupAtFinalMarker() {
        _ = dep.onRtpPayload(Data([0x67, 0x01]), marker: false, ts: 1000)
        let au = dep.onRtpPayload(Data([0x68, 0x02]), marker: true, ts: 1000)
        XCTAssertEqual(au?.nals.count, 2)
    }

    func testFuARebuildsNalWithReconstructedHeader() {
        XCTAssertNil(rtp(fuPayload(start: true, end: false, nri: 3, type: 5, data: Array("ABC".utf8)), marker: false))
        let au = rtp(fuPayload(start: false, end: true, nri: 3, type: 5, data: Array("DEF".utf8)), marker: true)
        let nal = Array(au!.nals[0])
        XCTAssertEqual(nal[0], 0x65)
        XCTAssertEqual(Array(nal.dropFirst()), Array("ABCDEF".utf8))
    }

    func testFuAWithoutStartIsDroppedAndDoesNotCorruptStream() {
        XCTAssertNil(rtp(fuPayload(start: false, end: false, nri: 3, type: 5, data: Array("LIXO".utf8)), marker: false))
        XCTAssertNil(rtp(fuPayload(start: true, end: false, nri: 3, type: 5, data: Array("ABC".utf8)), marker: false))
        let au = rtp(fuPayload(start: false, end: true, nri: 3, type: 5, data: Array("DEF".utf8)), marker: true)
        XCTAssertEqual(Array(au!.nals[0].dropFirst()), Array("ABCDEF".utf8))
    }

    func testEndWithoutStartEmitsNoEmptyNal() {
        XCTAssertNil(rtp(fuPayload(start: false, end: true, nri: 3, type: 5, data: Array("XYZ".utf8)), marker: true))
    }

    func testStapAExtractsAggregatedNals() {
        let sps: [UInt8] = [0x67, 0x42, 0x00, 0x1F]
        let pps: [UInt8] = [0x68, 0xCE, 0x3C, 0x80]
        let au = rtp(stapA([sps, pps]), marker: true)
        XCTAssertEqual(au?.nals.map { Array($0) }, [sps, pps])
    }

    // issue #28 (sem marker)

    func testWithoutMarkerAccessUnitClosesOnTimestampChange() {
        XCTAssertNil(rtp(Data([0x65, 0x0A]), marker: false, ts: 1000))
        let au = rtp(Data([0x41, 0x0B]), marker: false, ts: 3033)
        XCTAssertEqual(au?.nals.map { Array($0) }, [[0x65, 0x0A]])
        XCTAssertEqual(au?.rtpTimestamp, 1000)
    }

    func testCameraWithoutMarkerProducesOneAuPerTimestamp() {
        XCTAssertNil(rtp(Data([0x67, 0x01]), marker: false, ts: 1000))
        XCTAssertNil(rtp(Data([0x68, 0x02]), marker: false, ts: 1000))
        let idr = rtp(Data([0x65, 0x03]), marker: false, ts: 3033)
        XCTAssertEqual(idr?.nals.count, 2)
        XCTAssertEqual(idr?.rtpTimestamp, 1000)
        let next = rtp(Data([0x41, 0x04]), marker: false, ts: 3066)
        XCTAssertEqual(next?.nals.count, 1)
        XCTAssertEqual(next?.rtpTimestamp, 3033)
    }

    func testIncompleteFuAtTimestampBoundaryDoesNotLeakIntoNext() {
        XCTAssertNil(rtp(fuPayload(start: true, end: false, nri: 3, type: 5, data: Array("ABC".utf8)), marker: false, ts: 1000))
        XCTAssertNil(rtp(Data([0x41, 0x0C]), marker: false, ts: 3033))
        XCTAssertNil(rtp(fuPayload(start: false, end: false, nri: 3, type: 5, data: Array("LIXO".utf8)), marker: false, ts: 3033))
        let au = rtp(fuPayload(start: true, end: true, nri: 3, type: 1, data: Array("XY".utf8)), marker: true, ts: 3033)
        XCTAssertEqual(au?.nals.count, 2)
        let nal = Array(au!.nals[1])
        XCTAssertEqual(nal[0], 0x61)
        XCTAssertEqual(Array(nal.dropFirst()), Array("XY".utf8))
    }

    func testAuClosedByMarkerOnNewTsComesBeforeNewAu() {
        XCTAssertNil(rtp(Data([0x65, 0x0A]), marker: false, ts: 1000))
        let previous = rtp(Data([0x65, 0x0B]), marker: true, ts: 3033)
        XCTAssertEqual(previous?.rtpTimestamp, 1000)
        let next = rtp(Data([0x65, 0x0C]), marker: false, ts: 3066)
        XCTAssertEqual(next?.rtpTimestamp, 3033)
        XCTAssertEqual(next?.nals.map { Array($0) }, [[0x65, 0x0B]])
    }
}
