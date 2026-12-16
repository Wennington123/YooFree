package br.yoofree.app.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class NetAddressTest {
    @Test fun plainIpUsesDefaultPort() {
        assertEquals(NetAddress("192.168.1.2", 554), NetAddress.parse("192.168.1.2"))
    }

    @Test fun ipWithPort() {
        assertEquals(NetAddress("192.168.1.2", 8554), NetAddress.parse("192.168.1.2:8554"))
        assertEquals(NetAddress("192.168.1.2", 10554), NetAddress.parse(" 192.168.1.2:10554 "))
    }

    @Test fun okamFullUrl() {
        val a = NetAddress.parse("rtsp://admin:secret@192.168.1.50:10554/tcp/av0_0")
        assertEquals(NetAddress("192.168.1.50", 10554, "admin", "secret", "tcp/av0_0"), a)
    }

    @Test fun invalidInputsRejected() {
        assertNull(NetAddress.parse(""))
        assertNull(NetAddress.parse("host:0"))
        assertNull(NetAddress.parse("1.2.3.4:99999"))
        assertNull(NetAddress.parse("1.2.3.4:554 5.6.7.8:554"))
        assertNull(NetAddress.parse("192.168.1.2:554192.168.1.2"))
        assertNull(NetAddress.parse("999.1.1.1"))
        assertNull(NetAddress.parse("192.168.1.2/foo"))
        assertNull(NetAddress.parse("rtsp://host:bad/path"))
    }
}
