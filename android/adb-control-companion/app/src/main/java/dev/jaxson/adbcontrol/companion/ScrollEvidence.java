package dev.jaxson.adbcontrol.companion;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

final class ScrollEvidence {
    enum Status {
        MOVED,
        DIRECTION_MISMATCH,
        UNKNOWN
    }

    final int delta;
    final int samples;
    final Status status;

    private ScrollEvidence(Status status, int delta, int samples) {
        this.status = status;
        this.delta = delta;
        this.samples = samples;
    }

    static ScrollEvidence evaluate(List<Integer> rawDeltas, int expectedSign) {
        List<Integer> moved = new ArrayList<>();
        for (int delta : rawDeltas) {
            if (Math.abs(delta) >= 4) {
                moved.add(delta);
            }
        }
        if (moved.size() < 2) {
            return new ScrollEvidence(Status.UNKNOWN, 0, moved.size());
        }

        int expected = 0;
        int opposite = 0;
        for (int delta : moved) {
            if (Integer.signum(delta) == expectedSign) {
                expected++;
            } else {
                opposite++;
            }
        }
        int required = (moved.size() * 2 + 2) / 3;
        int dominantSign;
        Status dominantStatus;
        if (expected >= required) {
            dominantSign = expectedSign;
            dominantStatus = Status.MOVED;
        } else if (opposite >= required) {
            dominantSign = -expectedSign;
            dominantStatus = Status.DIRECTION_MISMATCH;
        } else {
            return new ScrollEvidence(Status.UNKNOWN, 0, moved.size());
        }

        List<Integer> dominant = new ArrayList<>();
        for (int delta : moved) {
            if (Integer.signum(delta) == dominantSign) {
                dominant.add(delta);
            }
        }
        Collections.sort(dominant);
        int median = dominant.get(dominant.size() / 2);
        int tolerance = Math.max(8, Math.abs(median) / 2);
        int consistent = 0;
        for (int delta : dominant) {
            if (Math.abs(delta - median) <= tolerance) {
                consistent++;
            }
        }
        if (consistent < 2 || consistent < required) {
            return new ScrollEvidence(Status.UNKNOWN, 0, moved.size());
        }
        return new ScrollEvidence(dominantStatus, median, consistent);
    }
}
