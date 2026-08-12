package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public final class NodeIdentityTest {
    @Test
    public void matchingIdentityRequiresTheSameLiveNodeFields() {
        NodeIdentity observed = identity("node-1", 7, "title");

        assertTrue(observed.matches(identity("node-1", 7, "title")));
        assertFalse(observed.matches(identity("node-2", 7, "title")));
        assertFalse(observed.matches(identity("node-1", 8, "title")));
        assertFalse(observed.matches(identity("node-1", 7, "changed")));
    }

    @Test
    public void newlyAppearingViewIdInvalidatesTheObservedIdentity() {
        NodeIdentity observed =
                new NodeIdentity("", 7, "pkg", "TextView", "", "title", "", false);
        NodeIdentity current =
                new NodeIdentity("", 7, "pkg", "TextView", "pkg:id/title", "title", "", false);

        assertFalse(observed.matches(current));
    }

    private static NodeIdentity identity(String uniqueId, int windowId, String text) {
        return new NodeIdentity(
                uniqueId,
                windowId,
                "pkg",
                "TextView",
                "pkg:id/title",
                text,
                "description",
                false);
    }
}
