import XCTest
@testable import YooFree

final class SdpParserTests: XCTestCase {
    func testParsesAvcWithRtpmapAndSprop() {
        let sps: [UInt8] = [0x67, 0x42, 0x00, 0x1F]
        let pps: [UInt8] = [0x68, 0xCE, 0x3C, 0x80]
        let sdp = """
            m=video 0 RTP/AVP 96
            a=rtpmap:96 H264/90000
            a=fmtp:96 packetization-mode=1; sprop-parameter-sets=\(b64(sps)),\(b64(pps))
            a=control:trackID=0
            m=audio 0 RTP/AVP 8
            a=rtpmap:8 PCMA/8000
            a=control:trackID=1
        """
        let info = SdpParser.parse(
            sdp: sdp,
            base: "rtsp://192.168.1.50:10554/tcp/av0_0",
            host: "192.168.1.50",
            port: 10554
        )
        XCTAssertEqual(info.videoUrl, "rtsp://192.168.1.50:10554/tcp/av0_0/trackID=0")
        XCTAssertEqual(info.audioUrl, "rtsp://192.168.1.50:10554/tcp/av0_0/trackID=1")
        XCTAssertEqual(info.videoCodec, "AVC")
        XCTAssertEqual(info.videoPts, [96])
        XCTAssertEqual(info.audioPts, [8])
        XCTAssertNotNil(info.sps)
        XCTAssertNotNil(info.pps)
    }

    func testInfersCodecFromSpropWithoutRtpmap() {
        let sps: [UInt8] = [0x42, 0x01, 0x01, 0x01]
        let sdp = "m=video 0 RTP/AVP 97\na=fmtp:97 sprop-sps=\(b64(sps));sprop-pps=AA==\na=control:streamid=0"
        let info = SdpParser.parse(sdp: sdp, base: "rtsp://10.0.0.2/13", host: "10.0.0.2", port: 554)
        XCTAssertEqual(info.videoCodec, "HEVC")
        XCTAssertEqual(info.videoPts, [97])
    }

    func testHevcRtpmapAndVps() {
        let sdp = "m=video 0 RTP/AVP 98\na=rtpmap:98 H265/90000\na=fmtp:98 sprop-vps=AA==;sprop-sps=AA==;sprop-pps=AA==\na=control:trackID=0"
        let info = SdpParser.parse(sdp: sdp, base: "rtsp://h/live", host: "h", port: 554)
        XCTAssertEqual(info.videoCodec, "HEVC")
        XCTAssertNotNil(info.vps)
    }

    private func b64(_ bytes: [UInt8]) -> String {
        Data(bytes).base64EncodedString()
    }
}
