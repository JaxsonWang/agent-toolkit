package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.json.JSONObject;
import org.junit.Test;

public final class NodeSelectorTest {
    @Test
    public void selectorUsesExactDeclaredFields() throws Exception {
        NodeSelector selector =
                NodeSelector.from(
                        new JSONObject()
                                .put("resource_id", "dev.example:id/submit")
                                .put("text", "Submit"));

        assertTrue(
                selector.matches(
                        node("dev.example:id/submit", "Submit", true, false, false)));
        assertFalse(
                selector.matches(
                        node("dev.example:id/other", "Submit", true, false, false)));
    }

    @Test
    public void selectorRejectsMissingOrEmptyFields() throws Exception {
        assertNull(NodeSelector.from(null));
        assertNull(NodeSelector.from(new JSONObject()));
        assertNull(NodeSelector.from(new JSONObject().put("text", "")));
    }

    @Test
    public void checkedStateRequiresCheckableEvidence() throws Exception {
        JSONObject regular = node("dev.example:id/label", "Label", true, false, false);
        JSONObject checked = node("dev.example:id/check", "Check", true, true, true);

        assertNull(NodeSelector.conditionMet(regular, "unchecked"));
        assertTrue(NodeSelector.conditionMet(checked, "checked"));
        assertTrue(NodeSelector.conditionMet(null, "absent"));
    }

    @Test
    public void truncatedTreeCannotProveNodeAbsence() {
        assertFalse(NodeSelector.hasCompleteEvidence(null, "absent", true));
        assertTrue(NodeSelector.hasCompleteEvidence(null, "absent", false));
        assertTrue(NodeSelector.hasCompleteEvidence(null, "present", true));
    }

    private static JSONObject node(
            String resourceId,
            String text,
            boolean enabled,
            boolean checkable,
            boolean checked)
            throws Exception {
        return new JSONObject()
                .put("resource_id", resourceId)
                .put("text", text)
                .put("enabled", enabled)
                .put("checkable", checkable)
                .put("checked", checked);
    }
}
