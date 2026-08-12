package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public final class TextMutationContractTest {
    @Test
    public void unverifiedTextIsNotAConfirmedMutation() {
        assertFalse(
                ControlAccessibilityService.textMutationVerified(
                        false, true, false, false));
    }

    @Test
    public void replacementDoesNotRequireSelectionEvidence() {
        assertTrue(
                ControlAccessibilityService.textMutationVerified(
                        true, false, false, false));
        assertFalse(
                ControlAccessibilityService.textMutationVerified(
                        true, true, false, false));
    }
}
