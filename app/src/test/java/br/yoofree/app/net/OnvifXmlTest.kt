package br.yoofree.app.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Locale

class OnvifXmlTest {
    @Test fun `ptz usa ponto decimal mesmo em pt-BR e manda timeout`() {
        val prev = Locale.getDefault()
        try {
            Locale.setDefault(Locale("pt", "BR"))
            val body = onvifMoveBody(-0.5, 0.25, 0.0, "token1")
            assertTrue(body.contains("x=\"-0.50\" y=\"0.25\""))
            assertFalse(body.contains(","))
            assertTrue(body.contains("<tptz:Timeout>PT1S</tptz:Timeout>"))
            assertTrue(body.contains("<tptz:ProfileToken>token1</tptz:ProfileToken>"))
        } finally {
            Locale.setDefault(prev)
        }
    }

    @Test fun `ws-security escapa usuario e senha`() {
        val header = onvifSecurityHeader("admin", "a&b<c")
        assertTrue(header.contains("UsernameToken"))
        assertTrue(header.contains("a&amp;b&lt;c"))
        val env = onvifEnvelope(onvifStopBody("t"), header)
        assertTrue(env.contains("<s:Header>"))
        assertTrue(env.contains("</s:Body></s:Envelope>"))
    }

    @Test fun `detecta soap fault e esconde senha`() {
        val fault = "<s:Envelope><s:Body><s:Fault><s:Reason><s:Text>senha secreta errada</s:Text></s:Reason></s:Fault></s:Body></s:Envelope>"
        val msg = onvifFaultMessage(fault, "secreta")
        assertNotNull(msg)
        assertTrue(msg!!.contains("***"))
        assertFalse(msg.contains("secreta"))
        assertNull(onvifFaultMessage("<s:Envelope><s:Body><ok/></s:Body></s:Envelope>", "x"))
    }

    @Test fun `continuous move formatado em locale US`() {
        val prev = Locale.getDefault()
        try {
            Locale.setDefault(Locale("pt", "BR"))
            val full = onvifMoveBody(0.5, 0.0, 0.5, "IPCProfilesToken0")
            assertTrue(full.contains("<tt:PanTilt x=\"0.50\" y=\"0.00\"/>"))
            assertTrue(full.contains("<tt:Zoom x=\"0.50\"/>"))
        } finally {
            Locale.setDefault(prev)
        }
    }
}
