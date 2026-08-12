package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public final class AuthStoreTest {
    @Test
    public void tokenLengthMustStayWithinProtocolBounds() {
        assertFalse(AuthStore.valid(null));
        assertFalse(AuthStore.valid("x".repeat(31)));
        assertTrue(AuthStore.valid("x".repeat(32)));
        assertTrue(AuthStore.valid("x".repeat(256)));
        assertFalse(AuthStore.valid("x".repeat(257)));
    }
}
