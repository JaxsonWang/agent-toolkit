package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;

import org.junit.Test;

public final class TextEditPlanTest {
    @Test
    public void insertionUsesUtf16SelectionOffsets() {
        TextEditPlan plan = TextEditPlan.insert(false, "A😀B", 1, 3, "中");

        assertEquals("A中B", plan.replacement);
        assertEquals(2, plan.cursor);
    }

    @Test
    public void unavailableOrInvalidSelectionIsRejected() {
        assertNull(TextEditPlan.insert(false, "", -1, -1, "x"));
        assertNull(TextEditPlan.insert(false, "abc", 2, 1, "x"));
        assertNull(TextEditPlan.insert(false, "abc", 0, 4, "x"));
    }

    @Test
    public void passwordTextIsRejected() {
        assertNull(TextEditPlan.insert(true, "••••", 4, 4, "x"));
    }
}
