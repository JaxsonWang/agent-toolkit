package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public final class RootProviderTest {
    @Test
    public void typedRootCommandStartsWithIdentityProbe() {
        assertTrue(RootProvider.withIdentity("am force-stop dev.example").startsWith("id; "));
    }

    @Test
    public void rootSuccessRequiresExitZeroTimeoutClearAndUidZero() {
        assertTrue(RootProvider.commandSucceeded(0, false, "uid=0(root) gid=0(root)"));
        assertFalse(RootProvider.commandSucceeded(0, false, "uid=2000(shell) gid=2000(shell)"));
        assertFalse(
                RootProvider.commandSucceeded(
                        0, false, "uid=2000(shell)\ncommand output mentions uid=0(root)"));
        assertFalse(RootProvider.commandSucceeded(1, false, "uid=0(root) gid=0(root)"));
        assertFalse(RootProvider.commandSucceeded(0, true, "uid=0(root) gid=0(root)"));
    }

    @Test
    public void accessibilityCommandRecognizesFullAndShortComponentNames() {
        String command = RootProvider.enableAccessibilityCommand();

        assertTrue(
                command.contains(
                        "dev.jaxson.adbcontrol.companion/"
                                + "dev.jaxson.adbcontrol.companion.ControlAccessibilityService"));
        assertTrue(
                command.contains(
                        "dev.jaxson.adbcontrol.companion/.ControlAccessibilityService"));
        assertTrue(command.contains("settings put secure accessibility_enabled 1"));
    }
}
