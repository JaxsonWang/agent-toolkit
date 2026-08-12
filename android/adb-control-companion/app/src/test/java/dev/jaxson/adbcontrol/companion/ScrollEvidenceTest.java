package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertEquals;

import java.util.Arrays;
import org.junit.Test;

public final class ScrollEvidenceTest {
    @Test
    public void oneAnchorDoesNotProveMovement() {
        assertEquals(
                ScrollEvidence.Status.UNKNOWN,
                ScrollEvidence.evaluate(Arrays.asList(-40), -1).status);
    }

    @Test
    public void twoConsistentAnchorsProveMovement() {
        ScrollEvidence evidence = ScrollEvidence.evaluate(Arrays.asList(-40, -43), -1);

        assertEquals(ScrollEvidence.Status.MOVED, evidence.status);
        assertEquals(2, evidence.samples);
    }

    @Test
    public void consistentOppositeMotionIsRejected() {
        assertEquals(
                ScrollEvidence.Status.DIRECTION_MISMATCH,
                ScrollEvidence.evaluate(Arrays.asList(40, 43, 39), -1).status);
    }

    @Test
    public void cancellingOrDispersedMotionRemainsUnknown() {
        assertEquals(
                ScrollEvidence.Status.UNKNOWN,
                ScrollEvidence.evaluate(Arrays.asList(-40, 42), -1).status);
        assertEquals(
                ScrollEvidence.Status.UNKNOWN,
                ScrollEvidence.evaluate(Arrays.asList(-10, -90, -180), -1).status);
        assertEquals(
                ScrollEvidence.Status.UNKNOWN,
                ScrollEvidence.evaluate(
                                Arrays.asList(-40, -41, -42, -1_000, 40, 41), -1)
                        .status);
    }
}
