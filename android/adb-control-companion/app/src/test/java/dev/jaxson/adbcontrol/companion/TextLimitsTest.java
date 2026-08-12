package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;

import org.junit.Test;

public final class TextLimitsTest {
    @Test
    public void inputRejectsEmptyAndOverLimitText() {
        assertEquals("INVALID_TEXT", TextLimits.violation("", TextLimits.INPUT, false));
        assertEquals(
                "TEXT_TOO_LONG",
                TextLimits.violation("x".repeat(TextLimits.INPUT + 1), TextLimits.INPUT, false));
        assertNull(TextLimits.violation("x".repeat(TextLimits.INPUT), TextLimits.INPUT, false));
    }

    @Test
    public void replaceAndClipboardOperationsAllowEmptyText() {
        assertNull(TextLimits.violation("", TextLimits.REPLACE, true));
        assertNull(TextLimits.violation("", TextLimits.CLIPBOARD, true));
    }

    @Test
    public void unicodeLimitCountsCodePointsRatherThanUtf16Units() {
        assertEquals(1, TextLimits.characters("😀"));
        assertNull(TextLimits.violation("😀".repeat(TextLimits.INPUT), TextLimits.INPUT, false));
        assertEquals(
                "TEXT_TOO_LONG",
                TextLimits.violation(
                        "😀".repeat(TextLimits.INPUT + 1), TextLimits.INPUT, false));
    }
}
