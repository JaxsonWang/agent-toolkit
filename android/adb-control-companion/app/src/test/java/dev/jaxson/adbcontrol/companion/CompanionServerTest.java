package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertThrows;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import org.junit.Test;
import org.json.JSONObject;

public final class CompanionServerTest {
    @Test
    public void strengthenedActionContractUsesProtocolTwo() {
        assertEquals(2, CompanionServer.PROTOCOL_VERSION);
    }

    @Test
    public void newlineDelimitedRequestIsReadWithoutTheDelimiter() throws Exception {
        assertArrayEquals(
                "request".getBytes(StandardCharsets.UTF_8),
                CompanionServer.readLine(
                        new ByteArrayInputStream("request\nignored".getBytes(StandardCharsets.UTF_8))));
    }

    @Test
    public void requestOverTwoMibIsRejectedEvenWhenNewlineSharesTheLastRead() {
        byte[] request = new byte[2 * 1024 * 1024 + 2];
        request[request.length - 1] = '\n';

        assertThrows(
                IOException.class,
                () -> CompanionServer.readLine(new ByteArrayInputStream(request)));
    }

    @Test
    public void clientFailureLogDoesNotContainExceptionMessage() {
        String message =
                CompanionServer.clientFailureLogMessage(
                        new IllegalArgumentException("host_token=TOKEN text=secret"));

        assertFalse(message.contains("TOKEN"));
        assertFalse(message.contains("secret"));
        assertEquals(
                "Companion RPC client failed before a complete response. IllegalArgumentException",
                message);
    }

    @Test
    public void failureDetailsPreserveExistingAndOperationEvidence() throws Exception {
        JSONObject result =
                new JSONObject()
                        .put("ok", false)
                        .put("code", "SCROLL_OUTCOME_UNKNOWN")
                        .put("message", "Scroll outcome is unknown.")
                        .put("details", new JSONObject().put("reason", "insufficient anchors"))
                        .put("direction", "down")
                        .put("anchor_samples", 1);

        JSONObject details = CompanionServer.failureDetails(result);

        assertEquals("insufficient anchors", details.getString("reason"));
        assertEquals("down", details.getString("direction"));
        assertEquals(1, details.getInt("anchor_samples"));
        assertFalse(details.has("ok"));
        assertFalse(details.has("code"));
        assertFalse(details.has("message"));
    }
}
