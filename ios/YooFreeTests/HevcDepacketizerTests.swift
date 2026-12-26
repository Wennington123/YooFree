import XCTest
@testable import YooFree

final class HevcDepacketizerTests: XCTestCase {
    private let dep = HevcDepacketizer()

    private func fuPayload(start: Bool, end: Bool, type: UInt8, data: [UInt8]) -> Data {
        var p = [UInt8](repeating: 0, count: 3 + data.count)
        p[0] = UInt8(49 << 1) // payload header: tipo 49 (FU)
        p[1] = 0x01
        p[2] = (start ? 0x80 : 0) | (end ? 0x40 : 0) | type
        p.replaceSubrange(3..., with: data)
        return Data(p)
    }

    private func rtp(_ payload: Data, marker: Bool, ts: UInt32 = 1000) -> AccessUnit? {
        dep.onRtpPayload(payload, marker: marker, ts: ts)
    }

    func testSingleNalWithMarkerBecomesAccessUnit() {
        let nal: [UInt8] = [0x02, 0x01, 0x0A, 0x0B]
        let au = rtp(Data(nal), marker: true)
        XCTAssertEqual(au?.nals.count, 1)
        XCTAssertEqual(Array(au!.nals[0]), nal)
    }

    func testTwoNalsWithoutMarkerGroupAtFinalMarker() {
        _ = dep.onRtpPayload(Data([0x02, 0x01, 0x01]), marker: false, ts: 1000)
        let au = dep.onRtpPayload(Data([0x02, 0x01, 0x02]), marker: true, ts: 1000)
        XCTAssertEqual(au?.nals.count, 2)
    }

    func testFuRebuildsNalWithOriginalHeader() {
        XCTAssertNil(rtp(fuPayload(start: true, end: false, type: 1, data: Array("ABC".utf8)), marker: false))
        let au = rtp(fuPayload(start: false, end: true, type: 1, data: Array("DEF".utf8)), marker: true)
        let nal = Array(au!.nals[0])
        XCTAssertEqual(nal[0], UInt8(1 << 1))
        XCTAssertEqual(nal[1], 0x01)
        XCTAssertEqual(Array(nal.dropFirst(2)), Array("ABCDEF".utf8))
    }

    func testFuWithoutStartIsDroppedAndDoesNotCorruptStream() {
        XCTAssertNil(rtp(fuPayload(start: false, end: false, type: 1, data: Array("LIXO".utf8)), marker: false))
        XCTAssertNil(rtp(fuPayload(start: true, end: false, type: 1, data: Array("ABC".utf8)), marker: false))
        let au = rtp(fuPayload(start: false, end: true, type: 1, data: Array("DEF".utf8)), marker: true)
        XCTAssertEqual(au?.nals.count, 1)
        XCTAssertEqual(Array(au!.nals[0].dropFirst(2)), Array("ABCDEF".utf8))
    }

    func testEndWithoutStartEmitsNoEmptyNal() {
        XCTAssertNil(rtp(fuPayload(start: false, end: true, type: 1, data: Array("XYZ".utf8)), marker: true))
    }

    func testApExtractsAggregatedNals() {
        let nal1: [UInt8] = [0x02, 0x01, 0x11]
        let nal2: [UInt8] = [0x02, 0x01, 0x22, 0x23]
        var p: [UInt8] = [UInt8(48 << 1), 0x01]
        func put16(_ v: Int) {
            p.append(UInt8((v >> 8) & 0xFF))
            p.append(UInt8(v & 0xFF))
        }
        func putNal(_ n: [UInt8]) {
            put16(n.count)
            p.append(contentsOf: n)
        }
        putNal(nal1)
        putNal(nal2)
        let au = rtp(Data(p), marker: true)
        XCTAssertEqual(au?.nals.map { Array($0) }, [nal1, nal2])
    }

    // issue #28 (sem marker)

    func testWithoutMarkerAccessUnitClosesOnTimestampChange() {
        XCTAssertNil(rtp(Data([0x02, 0x01, 0x0A]), marker: false, ts: 1000))
        let au = rtp(Data([0x02, 0x01, 0x0B]), marker: false, ts: 1033)
        XCTAssertEqual(au?.nals.map { Array($0) }, [[0x02, 0x01, 0x0A]])
        XCTAssertEqual(au?.rtpTimestamp, 1000)
    }

    func testCameraWithoutMarkerGroupsVpsSpsPpsIdrByTimestamp() {
        XCTAssertNil(rtp(Data([0x40, 0x01, 0x01]), marker: false, ts: 1000))
        XCTAssertNil(rtp(Data([0x42, 0x01, 0x02]), marker: false, ts: 1000))
        XCTAssertNil(rtp(Data([0x44, 0x01, 0x03]), marker: false, ts: 1000))
        XCTAssertNil(rtp(Data([0x02, 0x01, 0x04]), marker: false, ts: 1000))
        let au = rtp(Data([0x02, 0x01, 0x05]), marker: false, ts: 3033)
        XCTAssertEqual(au?.nals.count, 4)
        XCTAssertEqual(au?.rtpTimestamp, 1000)
    }

    func testIncompleteFuAtTimestampBoundaryDoesNotLeakIntoNext() {
        XCTAssertNil(rtp(fuPayload(start: true, end: false, type: 19, data: Array("ABC".utf8)), marker: false, ts: 1000))
        XCTAssertNil(rtp(Data([0x02, 0x01, 0x0C]), marker: false, ts: 3033))
        XCTAssertNil(rtp(fuPayload(start: false, end: false, type: 19, data: Array("LIXO".utf8)), marker: false, ts: 3033))
        let au = rtp(fuPayload(start: true, end: true, type: 1, data: Array("XY".utf8)), marker: true, ts: 3033)
        XCTAssertEqual(au?.nals.count, 2)
        let nal = Array(au!.nals[1])
        XCTAssertEqual(nal[0], UInt8(1 << 1))
        XCTAssertEqual(nal[1], 0x01)
        XCTAssertEqual(Array(nal.dropFirst(2)), Array("XY".utf8))
    }
}
