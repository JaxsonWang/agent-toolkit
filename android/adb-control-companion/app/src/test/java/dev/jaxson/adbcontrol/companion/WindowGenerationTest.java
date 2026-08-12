package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.view.accessibility.AccessibilityEvent;
import org.junit.Test;

public final class WindowGenerationTest {
    @Test
    public void onlyTargetWindowContentChangesInvalidateNodeSnapshots() {
        assertTrue(
                ControlAccessibilityService.invalidatesWindowContent(
                        AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED));
        assertTrue(
                ControlAccessibilityService.invalidatesWindowContent(
                        AccessibilityEvent.TYPE_VIEW_SCROLLED));
        assertTrue(
                ControlAccessibilityService.invalidatesWindowContent(
                        AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED));
        assertTrue(
                ControlAccessibilityService.invalidatesWindowContent(
                        AccessibilityEvent.TYPE_VIEW_TEXT_SELECTION_CHANGED));
        assertFalse(
                ControlAccessibilityService.invalidatesWindowContent(
                        AccessibilityEvent.TYPE_NOTIFICATION_STATE_CHANGED));
        assertFalse(
                ControlAccessibilityService.invalidatesWindowContent(
                        AccessibilityEvent.TYPE_VIEW_CLICKED));
    }
}
