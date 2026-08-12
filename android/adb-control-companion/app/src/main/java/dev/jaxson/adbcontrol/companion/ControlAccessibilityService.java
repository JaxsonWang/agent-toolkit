package dev.jaxson.adbcontrol.companion;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Path;
import android.graphics.Rect;
import android.hardware.HardwareBuffer;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PersistableBundle;
import android.util.Base64;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import java.io.ByteArrayOutputStream;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;
import java.util.regex.Pattern;
import java.util.regex.PatternSyntaxException;
import org.json.JSONArray;
import org.json.JSONObject;

public final class ControlAccessibilityService extends AccessibilityService {
    private static final String CLIP_PREFIX = "adb_control_companion:";
    private static final AtomicReference<ControlAccessibilityService> CURRENT =
            new AtomicReference<>();
    private static final ExecutorService SCREENSHOT_EXECUTOR =
            Executors.newSingleThreadExecutor(
                    runnable -> {
                        Thread thread = new Thread(runnable, "companion-screenshot");
                        thread.setDaemon(true);
                        return thread;
                    });
    private static final long MAIN_CALL_TIMEOUT_MILLIS = 4_000;
    private static final int MAX_SCREENSHOT_BYTES = 20 * 1024 * 1024;
    private static final int MAX_SNAPSHOTS = 6;
    private static final int MAX_TREE_DEPTH = 24;
    private static final int MAX_VISITED_NODES = 4_000;
    private static final long SCROLL_VERIFY_TIMEOUT_MILLIS = 650;
    private static final long SNAPSHOT_TTL_MILLIS = 45_000;

    private final Object eventLock = new Object();
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final AtomicLong scrollSequence = new AtomicLong();
    private final LinkedHashMap<String, Snapshot> snapshots = new LinkedHashMap<>();
    private final Map<Integer, Long> windowContentGenerations = new HashMap<>();

    private volatile ScrollSignal latestScroll = ScrollSignal.empty();
    private volatile String serviceSessionId = UUID.randomUUID().toString();

    public static ControlAccessibilityService current() {
        return CURRENT.get();
    }

    String sessionId() {
        return serviceSessionId;
    }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        serviceSessionId = UUID.randomUUID().toString();
        windowContentGenerations.clear();
        snapshots.clear();
        CURRENT.set(this);
        CompanionServer.start(this);
    }

    @Override
    public boolean onUnbind(Intent intent) {
        CURRENT.compareAndSet(this, null);
        snapshots.clear();
        windowContentGenerations.clear();
        return super.onUnbind(intent);
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        if (invalidatesWindowContent(event.getEventType())) {
            windowContentGenerations.merge(event.getWindowId(), 1L, Long::sum);
        }
        if (event.getEventType() == AccessibilityEvent.TYPE_VIEW_SCROLLED) {
            latestScroll =
                    new ScrollSignal(
                            scrollSequence.incrementAndGet(),
                            string(event.getPackageName()),
                            event.getWindowId(),
                            Build.VERSION.SDK_INT >= 28 ? event.getScrollDeltaX() : 0,
                            Build.VERSION.SDK_INT >= 28 ? event.getScrollDeltaY() : 0);
        }
        synchronized (eventLock) {
            eventLock.notifyAll();
        }
    }

    @Override
    public void onInterrupt() {}

    JSONObject observe(int requestedMaxNodes, boolean includeScreenshot) {
        Snapshot snapshot = callMain(() -> captureSnapshot(requestedMaxNodes, true));
        if (snapshot == null) {
            return failure("NO_ACTIVE_WINDOW", "Accessibility has no active application window.");
        }
        JsonObject result = snapshot.toJson();
        result.put(
                "screenshot",
                includeScreenshot
                        ? captureScreenshot()
                        : new JsonObject().put("attached", false));
        return result.put("ok", true);
    }

    JSONObject tap(int x, int y, int durationMillis) {
        return dispatchScreenGesture(x, y, x, y, durationMillis, "GESTURE_TAP");
    }

    JSONObject longPress(int x, int y, int durationMillis) {
        return dispatchScreenGesture(x, y, x, y, durationMillis, "GESTURE_LONG_PRESS");
    }

    JSONObject swipe(int x1, int y1, int x2, int y2, int durationMillis) {
        if (x1 == x2 && y1 == y2) {
            return failure("INVALID_SWIPE", "Swipe start and end points must differ.");
        }
        return dispatchScreenGesture(x1, y1, x2, y2, durationMillis, "GESTURE_SWIPE");
    }

    JSONObject tapElement(NodeRequest request) {
        return nodeAction(request, AccessibilityNodeInfo.ACTION_CLICK, "ACTION_CLICK");
    }

    JSONObject longPressElement(NodeRequest request) {
        return nodeAction(request, AccessibilityNodeInfo.ACTION_LONG_CLICK, "ACTION_LONG_CLICK");
    }

    JSONObject inputText(String insertedText, NodeRequest request) {
        JSONObject result =
                callMain(
                        () -> {
                            ResolvedNode resolved = editableNode(request);
                            if (!resolved.ok()) {
                                return resolved.failure;
                            }
                            AccessibilityNodeInfo node = resolved.node;
                            TextEditPlan plan =
                                    TextEditPlan.insert(
                                            node.isPassword(),
                                            editableText(node),
                                            node.getTextSelectionStart(),
                                            node.getTextSelectionEnd(),
                                            insertedText);
                            if (plan == null) {
                                return failure(
                                        "TEXT_SELECTION_UNAVAILABLE",
                                        "The editable node did not expose a reliable cursor or selection.");
                            }
                            return setNodeText(node, plan.replacement, plan.cursor, true);
                        });
        return result == null ? serviceTimeout("editing text") : result;
    }

    JSONObject replaceText(String text, NodeRequest request) {
        JSONObject result =
                callMain(
                        () -> {
                            ResolvedNode resolved = editableNode(request);
                            return resolved.ok()
                                    ? setNodeText(resolved.node, text, text.length(), false)
                                    : resolved.failure;
                        });
        return result == null ? serviceTimeout("replacing text") : result;
    }

    JSONObject pasteText(String text) {
        JSONObject result =
                callMain(
                        () -> {
                            ResolvedNode resolved = editableNode(null);
                            if (!resolved.ok()) {
                                return resolved.failure;
                            }
                            AccessibilityNodeInfo node = resolved.node;
                            TextEditPlan plan =
                                    TextEditPlan.insert(
                                            node.isPassword(),
                                            editableText(node),
                                            node.getTextSelectionStart(),
                                            node.getTextSelectionEnd(),
                                            text);
                            if (plan == null) {
                                return failure(
                                        "TEXT_SELECTION_UNAVAILABLE",
                                        "The editable node did not expose a reliable cursor or selection.");
                            }
                            JSONObject direct =
                                    setNodeText(node, plan.replacement, plan.cursor, true);
                            if (direct.optBoolean("ok")) {
                                return direct.put("method", "ACTION_SET_TEXT_PASTE");
                            }
                            if (!"ACTION_FAILED".equals(direct.optString("code"))) {
                                return direct;
                            }
                            return pasteThroughClipboard(node, text, plan.replacement);
                        });
        return result == null ? serviceTimeout("pasting text") : result;
    }

    JSONObject setClipboard(String text) {
        JSONObject result = callMain(() -> setClipboardOnMain(text));
        return result == null ? serviceTimeout("writing the clipboard") : result;
    }

    JSONObject getClipboardText() {
        JSONObject result =
                callMain(
                        () -> {
                            try {
                                ClipboardManager clipboard =
                                        getSystemService(ClipboardManager.class);
                                ClipData clip = clipboard.getPrimaryClip();
                                if (clip == null || clip.getItemCount() == 0) {
                                    return failure(
                                            "CLIPBOARD_READ_FAILED",
                                            "Clipboard is empty or unavailable.");
                                }
                                CharSequence text = clip.getItemAt(0).coerceToText(this);
                                return success("CLIPBOARD_GET", true)
                                        .put("text", text == null ? "" : text.toString());
                            } catch (RuntimeException failure) {
                                return failure(
                                        "CLIPBOARD_READ_FAILED",
                                        failure.getClass().getSimpleName());
                            }
                        });
        return result == null ? serviceTimeout("reading the clipboard") : result;
    }

    JSONObject pressKey(String key) {
        int action;
        switch (key.toUpperCase(Locale.ROOT)) {
            case "BACK":
                action = GLOBAL_ACTION_BACK;
                break;
            case "HOME":
                action = GLOBAL_ACTION_HOME;
                break;
            case "RECENTS":
                action = GLOBAL_ACTION_RECENTS;
                break;
            default:
                return failure("UNSUPPORTED_KEY", "Companion supports BACK, HOME, and RECENTS.");
        }
        Boolean accepted = callMain(() -> performGlobalAction(action));
        if (accepted == null) {
            return serviceTimeout("pressing the global key");
        }
        return accepted
                ? success("GLOBAL_ACTION_" + key.toUpperCase(Locale.ROOT), false)
                : failure("ACTION_FAILED", "Android rejected the global action.");
    }

    JSONObject scroll(String requestedDirection, NodeRequest request) {
        String direction = requestedDirection.toLowerCase(Locale.ROOT);
        if (!direction.equals("up")
                && !direction.equals("down")
                && !direction.equals("left")
                && !direction.equals("right")) {
            return failure("INVALID_DIRECTION", "Direction must be up, down, left, or right.");
        }
        long beforeSequence = scrollSequence.get();
        ScrollDispatch dispatch = callMain(() -> prepareScroll(direction, request));
        if (dispatch == null) {
            return serviceTimeout("preparing the scroll action");
        }
        if (dispatch.failure != null) {
            return dispatch.failure;
        }
        if (!dispatch.actionAvailable) {
            return success("ACCESSIBILITY_SCROLL", true)
                    .put("direction", direction)
                    .put("moved", false)
                    .put("at_boundary", true)
                    .put("verified_by", "action_boundary");
        }
        if (!dispatch.accepted) {
            return failure("ACTION_FAILED", "Android rejected the scroll action.");
        }

        ScrollSignal signal =
                awaitScrollSignal(
                        beforeSequence,
                        dispatch.packageName,
                        dispatch.windowId,
                        SCROLL_VERIFY_TIMEOUT_MILLIS);
        int eventDelta = 0;
        if (signal != null) {
            eventDelta =
                    direction.equals("up") || direction.equals("down")
                            ? signal.deltaY
                            : signal.deltaX;
        }
        int expectedEventSign = direction.equals("down") || direction.equals("right") ? 1 : -1;
        if (eventDelta != 0) {
            if (Integer.signum(eventDelta) != expectedEventSign) {
                return failure("DIRECTION_MISMATCH", "Scroll event moved opposite the request.")
                        .put("direction", direction)
                        .put("delta_x", signal.deltaX)
                        .put("delta_y", signal.deltaY);
            }
            Boolean atBoundary = callMain(() -> !hasAction(dispatch.target, dispatch.actionId));
            return success("ACCESSIBILITY_SCROLL", true)
                    .put("direction", direction)
                    .put("moved", true)
                    .put("at_boundary", Boolean.TRUE.equals(atBoundary))
                    .put("verified_by", "scroll_event")
                    .put("delta_x", signal.deltaX)
                    .put("delta_y", signal.deltaY);
        }

        AnchorResult anchors = callMain(() -> verifyAnchorMotion(dispatch, direction));
        if (anchors == null) {
            return serviceTimeout("verifying the scroll action");
        }
        if (anchors.evidence.status == ScrollEvidence.Status.MOVED) {
            return success("ACCESSIBILITY_SCROLL", true)
                    .put("direction", direction)
                    .put("moved", true)
                    .put("at_boundary", anchors.atBoundary)
                    .put("verified_by", "anchor_motion")
                    .put("anchor_delta", anchors.evidence.delta)
                    .put("anchor_samples", anchors.evidence.samples);
        }
        if (anchors.evidence.status == ScrollEvidence.Status.DIRECTION_MISMATCH) {
            return failure("DIRECTION_MISMATCH", "Node anchors moved opposite the request.")
                    .put("direction", direction)
                    .put("anchor_delta", anchors.evidence.delta)
                    .put("anchor_samples", anchors.evidence.samples);
        }
        if (anchors.atBoundary) {
            return success("ACCESSIBILITY_SCROLL", true)
                    .put("direction", direction)
                    .put("moved", true)
                    .put("at_boundary", true)
                    .put("verified_by", "action_boundary");
        }
        return failure(
                        "ACTION_OUTCOME_UNKNOWN",
                        "Scroll was accepted, but movement was not established; observe again before retrying.")
                .put("direction", direction);
    }

    JSONObject waitText(String needle, int timeoutMillis, String mode, boolean includeDesc) {
        if (needle.isEmpty()) {
            return failure("INVALID_TEXT", "wait_text requires non-empty text.");
        }
        Pattern regex = null;
        if ("regex".equals(mode)) {
            try {
                regex = Pattern.compile(needle);
            } catch (PatternSyntaxException failure) {
                return failure("INVALID_REGEX", failure.getDescription());
            }
        } else if (!"contains".equals(mode) && !"exact".equals(mode) && !"prefix".equals(mode)) {
            return failure("INVALID_MATCH_MODE", "Unsupported text match mode.");
        }

        long deadline = System.currentTimeMillis() + timeoutMillis;
        int attempts = 0;
        while (true) {
            attempts++;
            Snapshot snapshot = callMain(() -> captureSnapshot(500, false));
            if (snapshot != null) {
                for (NodeRecord record : snapshot.nodes.values()) {
                    String text = record.json.optString("text", "");
                    String desc = includeDesc ? record.json.optString("desc", "") : "";
                    if (matches(text, needle, mode, regex) || matches(desc, needle, mode, regex)) {
                        return success("ACCESSIBILITY_EVENT_WAIT", true)
                                .put("attempts", attempts)
                                .put("matched_node", record.json);
                    }
                }
            }
            long remaining = deadline - System.currentTimeMillis();
            if (remaining <= 0) {
                return failure("TIMEOUT", "Timed out waiting for text.")
                        .put("attempts", attempts);
            }
            awaitEvent(Math.min(remaining, 500));
        }
    }

    JSONObject waitPackage(String packageName, int timeoutMillis) {
        if (packageName.isEmpty()) {
            return failure("INVALID_PACKAGE", "wait_package requires a package name.");
        }
        long deadline = System.currentTimeMillis() + timeoutMillis;
        int attempts = 0;
        String currentPackage = "";
        while (true) {
            attempts++;
            String observed = callMain(this::activePackage);
            currentPackage = observed == null ? "" : observed;
            if (packageName.equals(currentPackage)) {
                return success("ACCESSIBILITY_EVENT_WAIT", true)
                        .put("package", packageName)
                        .put("attempts", attempts);
            }
            long remaining = deadline - System.currentTimeMillis();
            if (remaining <= 0) {
                return failure("TIMEOUT", "Timed out waiting for package.")
                        .put("last_package", currentPackage)
                        .put("attempts", attempts);
            }
            awaitEvent(Math.min(remaining, 500));
        }
    }

    JSONObject waitNode(JSONObject selectorJson, String requestedCondition, int timeoutMillis) {
        NodeSelector selector = NodeSelector.from(selectorJson);
        if (selector == null) {
            return failure("INVALID_SELECTOR", "Provide at least one non-empty selector field.");
        }
        String condition = requestedCondition.toLowerCase(Locale.ROOT);
        if (!NodeSelector.validCondition(condition)) {
            return failure("INVALID_NODE_CONDITION", "Unsupported node wait condition.");
        }

        long deadline = System.currentTimeMillis() + timeoutMillis;
        int attempts = 0;
        JSONObject matched = null;
        while (true) {
            attempts++;
            Snapshot snapshot = callMain(() -> captureSnapshot(500, false));
            if (snapshot == null) {
                long remaining = deadline - System.currentTimeMillis();
                if (remaining <= 0) {
                    return failure("TIMEOUT", "Timed out without an active application window.")
                            .put("selector", selector.toJson())
                            .put("condition", condition)
                            .put("attempts", attempts);
                }
                awaitEvent(Math.min(remaining, 500));
                continue;
            }
            List<JSONObject> matches = new ArrayList<>();
            for (NodeRecord record : snapshot.nodes.values()) {
                if (selector.matches(record.json)) {
                    matches.add(record.json);
                }
            }
            if (matches.size() > 1) {
                JSONArray candidates = new JSONArray();
                for (int index = 0; index < Math.min(10, matches.size()); index++) {
                    candidates.put(matches.get(index));
                }
                return failure("AMBIGUOUS_NODE", "The selector matches multiple live nodes.")
                        .put("selector", selector.toJson())
                        .put("match_count", matches.size())
                        .put("candidates", candidates);
            }
            matched = matches.isEmpty() ? null : matches.get(0);
            Boolean conditionMet = NodeSelector.conditionMet(matched, condition);
            if (conditionMet == null) {
                return failure("NODE_STATE_UNAVAILABLE", "The matched node is not checkable.")
                        .put("condition", condition)
                        .put("matched_node", matched);
            }
            boolean evidenceComplete =
                    NodeSelector.hasCompleteEvidence(matched, condition, snapshot.truncated);
            if (conditionMet && evidenceComplete) {
                return success("ACCESSIBILITY_EVENT_WAIT", true)
                        .put("selector", selector.toJson())
                        .put("condition", condition)
                        .put("attempts", attempts)
                        .put("matched_node", matched == null ? JSONObject.NULL : matched);
            }
            long remaining = deadline - System.currentTimeMillis();
            if (remaining <= 0) {
                String message =
                        evidenceComplete
                                ? "Timed out waiting for the selected node condition."
                                : "Timed out because the UI tree remained truncated; node absence was not proven.";
                return failure("TIMEOUT", message)
                        .put("selector", selector.toJson())
                        .put("condition", condition)
                        .put("attempts", attempts)
                        .put("matched_node", matched == null ? JSONObject.NULL : matched)
                        .put("ui_tree_truncated", snapshot.truncated);
            }
            awaitEvent(Math.min(remaining, 500));
        }
    }

    private JSONObject nodeAction(NodeRequest request, int action, String method) {
        JSONObject result =
                callMain(
                        () -> {
                            ResolvedNode resolved = resolveNode(request);
                            if (!resolved.ok()) {
                                return resolved.failure;
                            }
                            AccessibilityNodeInfo target = resolved.node;
                            while (target != null && !hasAction(target, action)) {
                                target = target.getParent();
                            }
                            if (target == null) {
                                return failure(
                                        "ACTION_UNAVAILABLE",
                                        "Node and ancestors do not expose the action.");
                            }
                            if (!target.isEnabled()) {
                                return failure(
                                        "NODE_DISABLED", "The live action target is disabled.");
                            }
                            return target.performAction(action)
                                    ? success(method, false).put("index", request.index)
                                    : failure("ACTION_FAILED", "Android rejected the node action.");
                        });
        return result == null ? serviceTimeout("performing the node action") : result;
    }

    private ResolvedNode editableNode(NodeRequest request) {
        ResolvedNode resolved = request == null ? focusedEditableNode() : resolveNode(request);
        if (!resolved.ok()) {
            return resolved;
        }
        if (!resolved.node.isEditable()) {
            return ResolvedNode.failure("NODE_NOT_EDITABLE", "The selected node is not editable.");
        }
        if (!resolved.node.isEnabled()) {
            return ResolvedNode.failure("NODE_DISABLED", "The editable node is disabled.");
        }
        return resolved;
    }

    private ResolvedNode focusedEditableNode() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) {
            return ResolvedNode.failure("NO_ACTIVE_WINDOW", "No active Accessibility window.");
        }
        AccessibilityNodeInfo focused = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (focused == null || !focused.isFocused() || !focused.isEditable()) {
            return ResolvedNode.failure(
                    "NO_FOCUSED_EDITABLE",
                    "No focused editable Accessibility node is available.");
        }
        return ResolvedNode.success(focused);
    }

    private ResolvedNode resolveNode(NodeRequest request) {
        if (request == null
                || request.snapshotId.isEmpty()
                || request.serviceSessionId.isEmpty()
                || request.index < 0) {
            return ResolvedNode.failure("NO_OBSERVATION", "A complete node reference is required.");
        }
        if (!serviceSessionId.equals(request.serviceSessionId)) {
            return ResolvedNode.failure(
                    "COMPANION_SESSION_CHANGED",
                    "Accessibility service restarted after the observation.");
        }

        pruneSnapshots();
        Snapshot snapshot = snapshots.get(request.snapshotId);
        if (snapshot == null) {
            return ResolvedNode.failure(
                    "SNAPSHOT_EXPIRED", "Companion snapshot is missing or expired.");
        }
        if (snapshot.generation != request.contentGeneration) {
            return ResolvedNode.failure(
                    "OBSERVATION_CONTEXT_MISMATCH", "Snapshot generation mismatch.");
        }
        if (windowContentGeneration(snapshot.windowId) != snapshot.generation) {
            return ResolvedNode.failure(
                    "STALE_NODE", "Window content changed after the snapshot; observe again.");
        }

        NodeRecord record = snapshot.nodes.get(request.index);
        if (record == null) {
            return ResolvedNode.failure(
                    "INVALID_NODE_INDEX", "Snapshot has no requested node index.");
        }
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null
                || root.getWindowId() != snapshot.windowId
                || !snapshot.packageName.equals(string(root.getPackageName()))) {
            return ResolvedNode.failure(
                    "STALE_FOREGROUND", "Active window changed after observation.");
        }

        AccessibilityNodeInfo current = root;
        for (int childIndex : record.path) {
            current = current.getChild(childIndex);
            if (current == null) {
                return ResolvedNode.failure(
                        "STALE_NODE", "Observed node path no longer exists.");
            }
        }
        if (!record.identity.matches(NodeIdentity.from(current))) {
            return ResolvedNode.failure("IDENTITY_CHANGED", "Observed node identity changed.");
        }
        return ResolvedNode.success(current);
    }

    private JSONObject setNodeText(
            AccessibilityNodeInfo node, String text, int cursor, boolean verifySelection) {
        Bundle setText = new Bundle();
        setText.putCharSequence(
                AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text);
        boolean textAccepted;
        try {
            textAccepted = node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, setText);
        } catch (RuntimeException failure) {
            return failure("ACTION_OUTCOME_UNKNOWN", failure.getClass().getSimpleName());
        }
        if (!textAccepted) {
            return failure("ACTION_FAILED", "Editable node rejected ACTION_SET_TEXT.");
        }

        try {
            boolean selectionAccepted = true;
            if (verifySelection) {
                Bundle selection = new Bundle();
                selection.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_START_INT, cursor);
                selection.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_END_INT, cursor);
                selectionAccepted =
                        node.performAction(AccessibilityNodeInfo.ACTION_SET_SELECTION, selection);
            }
            boolean refreshed = node.refresh();
            boolean textVerified =
                    refreshed
                            && (node.isPassword()
                                    ? node.getText() == null || node.getText().length() == text.length()
                                    : text.contentEquals(editableText(node)));
            boolean selectionVerified =
                    !verifySelection
                            || (refreshed
                                    && node.getTextSelectionStart() == cursor
                                    && node.getTextSelectionEnd() == cursor);
            if (!textMutationVerified(
                    textVerified,
                    verifySelection,
                    selectionAccepted,
                    selectionVerified)) {
                return failure(
                        "ACTION_OUTCOME_UNKNOWN",
                        verifySelection
                                ? "ACTION_SET_TEXT was accepted, but exact text and cursor readback was not established."
                                : "ACTION_SET_TEXT was accepted, but exact text readback was not established.");
            }
            return success("ACTION_SET_TEXT", true)
                    .put("chars", TextLimits.characters(text));
        } catch (RuntimeException failure) {
            return failure("ACTION_OUTCOME_UNKNOWN", failure.getClass().getSimpleName());
        }
    }

    static boolean textMutationVerified(
            boolean textVerified,
            boolean selectionRequired,
            boolean selectionAccepted,
            boolean selectionVerified) {
        return textVerified
                && (!selectionRequired || (selectionAccepted && selectionVerified));
    }

    private String editableText(AccessibilityNodeInfo node) {
        CharSequence text = node.getText();
        return node.isShowingHintText() || text == null ? "" : text.toString();
    }

    private JSONObject pasteThroughClipboard(
            AccessibilityNodeInfo node, String inserted, String expected) {
        ClipboardManager clipboard = getSystemService(ClipboardManager.class);
        ClipData original;
        try {
            original = clipboard.getPrimaryClip();
        } catch (RuntimeException failure) {
            return failure("CLIPBOARD_READ_FAILED", failure.getClass().getSimpleName());
        }

        String label = CLIP_PREFIX + UUID.randomUUID();
        ClipData temporary = ClipData.newPlainText(label, inserted);
        if (Build.VERSION.SDK_INT >= 33) {
            PersistableBundle extras = new PersistableBundle();
            extras.putBoolean("android.content.extra.IS_SENSITIVE", true);
            temporary.getDescription().setExtras(extras);
        }
        try {
            clipboard.setPrimaryClip(temporary);
        } catch (RuntimeException failure) {
            return failure("CLIPBOARD_WRITE_FAILED", failure.getClass().getSimpleName());
        }

        JsonObject pasteResult;
        try {
            boolean accepted = node.performAction(AccessibilityNodeInfo.ACTION_PASTE);
            boolean verified = accepted && node.refresh() && expected.contentEquals(editableText(node));
            if (!accepted) {
                pasteResult = failure("ACTION_FAILED", "Editable node rejected ACTION_PASTE.");
            } else if (!verified) {
                pasteResult =
                        failure(
                                "ACTION_OUTCOME_UNKNOWN",
                                "ACTION_PASTE was accepted without exact readback.");
            } else {
                pasteResult = success("ACTION_PASTE", true);
            }
        } catch (RuntimeException failure) {
            pasteResult = failure("ACTION_OUTCOME_UNKNOWN", failure.getClass().getSimpleName());
        }

        boolean restored = restoreClipboard(clipboard, label, original);
        if (!restored) {
            return failure(
                            "ACTION_OUTCOME_UNKNOWN",
                            "Paste result or temporary clipboard restoration is unknown.")
                    .put("clipboard_written", true);
        }
        return pasteResult.put("clipboard_written", true).put("clipboard_restored", true);
    }

    private boolean restoreClipboard(ClipboardManager clipboard, String label, ClipData original) {
        try {
            ClipData current = clipboard.getPrimaryClip();
            if (current == null || !label.contentEquals(current.getDescription().getLabel())) {
                return false;
            }
            if (original != null) {
                clipboard.setPrimaryClip(original);
            } else if (Build.VERSION.SDK_INT >= 28) {
                clipboard.clearPrimaryClip();
            } else {
                clipboard.setPrimaryClip(ClipData.newPlainText("", ""));
            }
            return true;
        } catch (RuntimeException failure) {
            return false;
        }
    }

    private JSONObject setClipboardOnMain(String text) {
        try {
            ClipboardManager clipboard = getSystemService(ClipboardManager.class);
            if (text.isEmpty() && Build.VERSION.SDK_INT >= 28) {
                clipboard.clearPrimaryClip();
                return !clipboard.hasPrimaryClip()
                        ? success("CLIPBOARD_CLEAR", true).put("chars", 0)
                        : failure(
                                "ACTION_OUTCOME_UNKNOWN",
                                "Clipboard clear was accepted, but the clipboard is still populated.");
            }
            String label = "adb_control_companion:set:" + UUID.randomUUID();
            clipboard.setPrimaryClip(ClipData.newPlainText(label, text));
            ClipData current = clipboard.getPrimaryClip();
            if (current != null
                    && current.getItemCount() > 0
                    && label.contentEquals(current.getDescription().getLabel())) {
                CharSequence readback = current.getItemAt(0).coerceToText(this);
                if (readback != null && text.contentEquals(readback)) {
                    return success("CLIPBOARD_SET", true)
                            .put("chars", TextLimits.characters(text));
                }
            }
            return failure(
                    "ACTION_OUTCOME_UNKNOWN",
                    "Clipboard write was accepted, but exact readback was not established.");
        } catch (RuntimeException failure) {
            return failure("CLIPBOARD_WRITE_FAILED", failure.getClass().getSimpleName());
        }
    }

    private JSONObject dispatchScreenGesture(
            int x1, int y1, int x2, int y2, int durationMillis, String method) {
        int[] size = callMain(this::displaySize);
        if (size == null
                || x1 < 0
                || x1 >= size[0]
                || y1 < 0
                || y1 >= size[1]
                || x2 < 0
                || x2 >= size[0]
                || y2 < 0
                || y2 >= size[1]) {
            return failure(
                    "COORDINATE_OUT_OF_RANGE", "Gesture coordinate is outside the display.");
        }

        CountDownLatch latch = new CountDownLatch(1);
        AtomicBoolean claimed = new AtomicBoolean(false);
        AtomicReference<Boolean> completed = new AtomicReference<>(false);
        Runnable task =
                () -> {
                    if (!claimed.compareAndSet(false, true)) {
                        return;
                    }
                    Path path = new Path();
                    path.moveTo(x1, y1);
                    path.lineTo(x2, y2);
                    GestureDescription gesture =
                            new GestureDescription.Builder()
                                    .addStroke(
                                            new GestureDescription.StrokeDescription(
                                                    path, 0, durationMillis))
                                    .build();
                    boolean accepted =
                            dispatchGesture(
                                    gesture,
                                    new GestureResultCallback() {
                                        @Override
                                        public void onCompleted(GestureDescription description) {
                                            completed.set(true);
                                            latch.countDown();
                                        }

                                        @Override
                                        public void onCancelled(GestureDescription description) {
                                            latch.countDown();
                                        }
                                    },
                                    null);
                    if (!accepted) {
                        latch.countDown();
                    }
                };
        mainHandler.post(task);
        boolean interrupted = false;
        boolean finished = false;
        try {
            finished = latch.await(durationMillis + 2_000L, TimeUnit.MILLISECONDS);
        } catch (InterruptedException failure) {
            interrupted = true;
        }
        if (!finished) {
            if (claimed.compareAndSet(false, true)) {
                mainHandler.removeCallbacks(task);
                if (interrupted) {
                    Thread.currentThread().interrupt();
                    return failure("INTERRUPTED", "Gesture wait was interrupted.");
                }
                return failure(
                        "ACTION_OUTCOME_UNKNOWN",
                        "Gesture callback timed out; observe again before retrying.");
            }
            while (!finished) {
                try {
                    latch.await();
                    finished = true;
                } catch (InterruptedException failure) {
                    interrupted = true;
                }
            }
        }
        if (interrupted) {
            Thread.currentThread().interrupt();
        }
        return Boolean.TRUE.equals(completed.get())
                ? success(method, false).put("delivered", true)
                : failure("ACTION_FAILED", "Gesture was rejected or cancelled.");
    }

    private ScrollDispatch prepareScroll(String direction, NodeRequest request) {
        AccessibilityNodeInfo target;
        if (request != null) {
            ResolvedNode resolved = resolveNode(request);
            if (!resolved.ok()) {
                return ScrollDispatch.failure(resolved.failure);
            }
            target = resolved.node;
            while (target != null && !target.isScrollable()) {
                target = target.getParent();
            }
        } else {
            target = largestScrollable(getRootInActiveWindow());
        }
        if (target == null) {
            return ScrollDispatch.failure(
                    failure(
                            "SCROLL_TARGET_UNAVAILABLE",
                            "No scrollable Accessibility node is available."));
        }

        int directionalAction = directionalScrollAction(direction);
        int genericAction =
                direction.equals("down") || direction.equals("right")
                        ? AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
                        : AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD;
        int actionId;
        if (hasAction(target, directionalAction)) {
            actionId = directionalAction;
        } else if (hasAction(target, genericAction)) {
            actionId = genericAction;
        } else {
            return ScrollDispatch.boundary(target, directionalAction);
        }
        Map<String, Integer> anchors = scrollAnchors(target, direction);
        boolean accepted = target.performAction(actionId);
        return new ScrollDispatch(
                accepted,
                true,
                actionId,
                string(target.getPackageName()),
                target.getWindowId(),
                target,
                anchors,
                null);
    }

    private AnchorResult verifyAnchorMotion(ScrollDispatch dispatch, String direction) {
        if (!dispatch.target.refresh()) {
            return new AnchorResult(
                    ScrollEvidence.evaluate(new ArrayList<>(), 1), false);
        }
        Map<String, Integer> after = scrollAnchors(dispatch.target, direction);
        List<Integer> deltas = new ArrayList<>();
        for (Map.Entry<String, Integer> entry : dispatch.beforeAnchors.entrySet()) {
            Integer current = after.get(entry.getKey());
            if (current != null) {
                deltas.add(current - entry.getValue());
            }
        }
        int expectedAnchorSign = direction.equals("down") || direction.equals("right") ? -1 : 1;
        return new AnchorResult(
                ScrollEvidence.evaluate(deltas, expectedAnchorSign),
                !hasAction(dispatch.target, dispatch.actionId));
    }

    private Map<String, Integer> scrollAnchors(
            AccessibilityNodeInfo target, String direction) {
        Map<String, List<Integer>> grouped = new HashMap<>();
        ArrayDeque<AccessibilityNodeInfo> queue = new ArrayDeque<>();
        queue.add(target);
        int visited = 0;
        while (!queue.isEmpty() && visited < 256 && grouped.size() < 96) {
            AccessibilityNodeInfo node = queue.removeFirst();
            visited++;
            Rect bounds = new Rect();
            node.getBoundsInScreen(bounds);
            String key = anchorKey(node);
            if (!key.isEmpty()
                    && node.isVisibleToUser()
                    && bounds.width() > 2
                    && bounds.height() > 2) {
                int position =
                        direction.equals("up") || direction.equals("down")
                                ? bounds.centerY()
                                : bounds.centerX();
                grouped.computeIfAbsent(key, ignored -> new ArrayList<>()).add(position);
            }
            for (int index = 0; index < node.getChildCount(); index++) {
                AccessibilityNodeInfo child = node.getChild(index);
                if (child != null) {
                    queue.add(child);
                }
            }
        }
        Map<String, Integer> unique = new HashMap<>();
        for (Map.Entry<String, List<Integer>> entry : grouped.entrySet()) {
            if (entry.getValue().size() == 1) {
                unique.put(entry.getKey(), entry.getValue().get(0));
            }
        }
        return unique;
    }

    private AccessibilityNodeInfo largestScrollable(AccessibilityNodeInfo root) {
        if (root == null) {
            return null;
        }
        AccessibilityNodeInfo best = null;
        long bestArea = -1;
        ArrayDeque<AccessibilityNodeInfo> queue = new ArrayDeque<>();
        queue.add(root);
        int visited = 0;
        while (!queue.isEmpty() && visited < MAX_VISITED_NODES) {
            AccessibilityNodeInfo node = queue.removeFirst();
            visited++;
            if (node.isScrollable() && node.isVisibleToUser()) {
                Rect bounds = new Rect();
                node.getBoundsInScreen(bounds);
                long area = (long) bounds.width() * bounds.height();
                if (area > bestArea) {
                    best = node;
                    bestArea = area;
                }
            }
            for (int index = 0; index < node.getChildCount(); index++) {
                AccessibilityNodeInfo child = node.getChild(index);
                if (child != null) {
                    queue.add(child);
                }
            }
        }
        return best;
    }

    private ScrollSignal awaitScrollSignal(
            long afterSequence, String packageName, int windowId, long timeoutMillis) {
        long deadline = System.currentTimeMillis() + timeoutMillis;
        while (true) {
            ScrollSignal signal = latestScroll;
            if (signal.sequence > afterSequence
                    && packageName.equals(signal.packageName)
                    && windowId == signal.windowId) {
                return signal;
            }
            long remaining = deadline - System.currentTimeMillis();
            if (remaining <= 0) {
                return null;
            }
            awaitEvent(remaining);
        }
    }

    private Snapshot captureSnapshot(int maxNodes, boolean persist) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) {
            return null;
        }
        Snapshot snapshot =
                new Snapshot(
                        UUID.randomUUID().toString().replace("-", ""),
                        serviceSessionId,
                        windowContentGeneration(root.getWindowId()),
                        System.currentTimeMillis() + SNAPSHOT_TTL_MILLIS,
                        string(root.getPackageName()),
                        root.getWindowId(),
                        maxNodes);
        int[] visited = {0};
        visitNode(root, new int[0], null, null, null, snapshot, visited, 0);
        if (persist) {
            pruneSnapshots();
            snapshots.put(snapshot.id, snapshot);
            while (snapshots.size() > MAX_SNAPSHOTS) {
                snapshots.remove(snapshots.keySet().iterator().next());
            }
        }
        return snapshot;
    }

    private void visitNode(
            AccessibilityNodeInfo node,
            int[] path,
            Rect inheritedClick,
            Rect inheritedLongClick,
            Rect inheritedScroll,
            Snapshot snapshot,
            int[] visited,
            int depth) {
        if (snapshot.truncated || depth > MAX_TREE_DEPTH || visited[0] >= MAX_VISITED_NODES) {
            snapshot.truncated = true;
            return;
        }
        visited[0]++;
        Rect bounds = new Rect();
        node.getBoundsInScreen(bounds);
        Rect clickBounds = node.isClickable() ? new Rect(bounds) : inheritedClick;
        Rect longBounds = node.isLongClickable() ? new Rect(bounds) : inheritedLongClick;
        Rect scrollBounds = node.isScrollable() ? new Rect(bounds) : inheritedScroll;
        boolean meaningful =
                !string(node.getText()).isEmpty()
                        || !string(node.getContentDescription()).isEmpty()
                        || !string(node.getViewIdResourceName()).isEmpty()
                        || node.isClickable()
                        || node.isLongClickable()
                        || node.isScrollable()
                        || node.isEditable()
                        || node.isFocused();
        if (node.isVisibleToUser()
                && bounds.width() > 2
                && bounds.height() > 2
                && meaningful) {
            if (snapshot.nodes.size() >= snapshot.maxNodes) {
                snapshot.truncated = true;
                return;
            }
            int index = snapshot.nodes.size();
            snapshot.nodes.put(
                    index,
                    NodeRecord.create(
                            index,
                            path,
                            node,
                            bounds,
                            clickBounds,
                            longBounds,
                            scrollBounds));
        }
        for (int childIndex = 0; childIndex < node.getChildCount(); childIndex++) {
            AccessibilityNodeInfo child = node.getChild(childIndex);
            if (child == null) {
                continue;
            }
            int[] childPath = new int[path.length + 1];
            System.arraycopy(path, 0, childPath, 0, path.length);
            childPath[path.length] = childIndex;
            visitNode(
                    child,
                    childPath,
                    clickBounds,
                    longBounds,
                    scrollBounds,
                    snapshot,
                    visited,
                    depth + 1);
        }
    }

    private JSONObject captureScreenshot() {
        if (Build.VERSION.SDK_INT < 30) {
            return new JsonObject()
                    .put("attached", false)
                    .put("code", "SCREENSHOT_UNAVAILABLE")
                    .put("message", "Accessibility screenshots require Android 11 or newer.");
        }
        CountDownLatch latch = new CountDownLatch(1);
        AtomicReference<JSONObject> result = new AtomicReference<>();
        mainHandler.post(
                () ->
                        takeScreenshot(
                                0,
                                SCREENSHOT_EXECUTOR,
                                new TakeScreenshotCallback() {
                                    @Override
                                    public void onSuccess(ScreenshotResult screenshot) {
                                        HardwareBuffer buffer = screenshot.getHardwareBuffer();
                                        Bitmap wrapped = null;
                                        Bitmap bitmap = null;
                                        try {
                                            wrapped =
                                                    Bitmap.wrapHardwareBuffer(
                                                            buffer, screenshot.getColorSpace());
                                            if (wrapped == null) {
                                                result.set(
                                                        new JsonObject()
                                                                .put("attached", false)
                                                                .put(
                                                                        "code",
                                                                        "SCREENSHOT_INVALID"));
                                                return;
                                            }
                                            bitmap = wrapped.copy(Bitmap.Config.ARGB_8888, false);
                                            if (bitmap == null) {
                                                result.set(
                                                        new JsonObject()
                                                                .put("attached", false)
                                                                .put(
                                                                        "code",
                                                                        "SCREENSHOT_INVALID"));
                                                return;
                                            }
                                            ByteArrayOutputStream output =
                                                    new ByteArrayOutputStream();
                                            bitmap.compress(Bitmap.CompressFormat.PNG, 100, output);
                                            byte[] png = output.toByteArray();
                                            result.set(
                                                    png.length > MAX_SCREENSHOT_BYTES
                                                            ? new JsonObject()
                                                                    .put("attached", false)
                                                                    .put(
                                                                            "code",
                                                                            "SCREENSHOT_TOO_LARGE")
                                                                    .put("bytes", png.length)
                                                            : new JsonObject()
                                                                    .put("attached", true)
                                                                    .put(
                                                                            "png_base64",
                                                                            Base64.encodeToString(
                                                                                    png,
                                                                                    Base64.NO_WRAP)));
                                        } finally {
                                            if (bitmap != null) {
                                                bitmap.recycle();
                                            }
                                            if (wrapped != null) {
                                                wrapped.recycle();
                                            }
                                            buffer.close();
                                            latch.countDown();
                                        }
                                    }

                                    @Override
                                    public void onFailure(int errorCode) {
                                        result.set(
                                                new JsonObject()
                                                        .put("attached", false)
                                                        .put("code", "SCREENSHOT_FAILED")
                                                        .put("android_error", errorCode));
                                        latch.countDown();
                                    }
                                }));
        try {
            if (!latch.await(6, TimeUnit.SECONDS)) {
                return new JsonObject()
                        .put("attached", false)
                        .put("code", "SCREENSHOT_TIMEOUT");
            }
            return result.get() == null
                    ? new JsonObject()
                            .put("attached", false)
                            .put("code", "SCREENSHOT_FAILED")
                    : result.get();
        } catch (InterruptedException failure) {
            Thread.currentThread().interrupt();
            return new JsonObject().put("attached", false).put("code", "INTERRUPTED");
        }
    }

    private int[] displaySize() {
        Rect bounds;
        if (Build.VERSION.SDK_INT >= 30) {
            WindowManager windowManager = getSystemService(WindowManager.class);
            bounds = windowManager.getCurrentWindowMetrics().getBounds();
        } else {
            bounds =
                    new Rect(
                            0,
                            0,
                            getResources().getDisplayMetrics().widthPixels,
                            getResources().getDisplayMetrics().heightPixels);
        }
        return new int[] {bounds.width(), bounds.height()};
    }

    private String activePackage() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        return root == null ? "" : string(root.getPackageName());
    }

    private long windowContentGeneration(int windowId) {
        return windowContentGenerations.getOrDefault(windowId, 0L);
    }

    static boolean invalidatesWindowContent(int eventType) {
        return eventType == AccessibilityEvent.TYPE_VIEW_SCROLLED
                || eventType == AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED
                || eventType == AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED
                || eventType == AccessibilityEvent.TYPE_VIEW_TEXT_SELECTION_CHANGED;
    }

    private void pruneSnapshots() {
        long now = System.currentTimeMillis();
        snapshots.entrySet().removeIf(entry -> entry.getValue().expiresAtMillis <= now);
    }

    private void awaitEvent(long millis) {
        synchronized (eventLock) {
            try {
                eventLock.wait(Math.max(1, millis));
            } catch (InterruptedException failure) {
                Thread.currentThread().interrupt();
            }
        }
    }

    private <T> T callMain(Callable<T> callable) {
        if (Looper.myLooper() == Looper.getMainLooper()) {
            try {
                return callable.call();
            } catch (Exception failure) {
                throw new IllegalStateException(failure);
            }
        }
        CountDownLatch latch = new CountDownLatch(1);
        AtomicBoolean claimed = new AtomicBoolean(false);
        AtomicReference<T> value = new AtomicReference<>();
        AtomicReference<Throwable> failure = new AtomicReference<>();
        Runnable task =
                () -> {
                    if (!claimed.compareAndSet(false, true)) {
                        return;
                    }
                    try {
                        value.set(callable.call());
                    } catch (Throwable throwable) {
                        failure.set(throwable);
                    } finally {
                        latch.countDown();
                    }
                };
        mainHandler.post(task);
        boolean interrupted = false;
        boolean completed = false;
        try {
            completed = latch.await(MAIN_CALL_TIMEOUT_MILLIS, TimeUnit.MILLISECONDS);
        } catch (InterruptedException waitInterrupted) {
            interrupted = true;
        }
        if (!completed) {
            if (claimed.compareAndSet(false, true)) {
                mainHandler.removeCallbacks(task);
                if (interrupted) {
                    Thread.currentThread().interrupt();
                }
                return null;
            }
            while (!completed) {
                try {
                    latch.await();
                    completed = true;
                } catch (InterruptedException waitInterrupted) {
                    interrupted = true;
                }
            }
        }
        if (interrupted) {
            Thread.currentThread().interrupt();
        }
        if (failure.get() != null) {
            throw new IllegalStateException(failure.get());
        }
        return value.get();
    }

    private static int directionalScrollAction(String direction) {
        switch (direction) {
            case "up":
                return AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_UP.getId();
            case "down":
                return AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_DOWN.getId();
            case "left":
                return AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_LEFT.getId();
            default:
                return AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_RIGHT.getId();
        }
    }

    private static boolean hasAction(AccessibilityNodeInfo node, int actionId) {
        for (AccessibilityNodeInfo.AccessibilityAction action : node.getActionList()) {
            if (action.getId() == actionId) {
                return true;
            }
        }
        return false;
    }

    private static boolean matches(String value, String needle, String mode, Pattern regex) {
        switch (mode) {
            case "exact":
                return value.equals(needle);
            case "prefix":
                return value.startsWith(needle);
            case "regex":
                return regex != null && regex.matcher(value).find();
            default:
                return value.toLowerCase(Locale.ROOT).contains(needle.toLowerCase(Locale.ROOT));
        }
    }

    private static String anchorKey(AccessibilityNodeInfo node) {
        String viewId = string(node.getViewIdResourceName());
        String description = string(node.getContentDescription());
        String text = node.isPassword() ? "" : string(node.getText());
        if (viewId.isEmpty() && description.isEmpty() && text.isEmpty()) {
            return "";
        }
        return string(node.getPackageName())
                + "|"
                + string(node.getClassName())
                + "|"
                + viewId
                + "|"
                + description
                + "|"
                + text;
    }

    private static JsonObject success(String method, boolean verified) {
        return new JsonObject().put("ok", true).put("method", method).put("verified", verified);
    }

    static JsonObject failure(String code, String message) {
        return new JsonObject().put("ok", false).put("code", code).put("message", message);
    }

    private static JsonObject serviceTimeout(String operation) {
        return failure("SERVICE_TIMEOUT", "Timed out while " + operation + ".");
    }

    private static String string(CharSequence value) {
        return value == null ? "" : value.toString();
    }

    private static JSONObject rectJson(Rect rect) {
        return rect == null
                ? null
                : new JsonObject()
                        .put("left", rect.left)
                        .put("top", rect.top)
                        .put("right", rect.right)
                        .put("bottom", rect.bottom);
    }

    private static final class Snapshot {
        final long expiresAtMillis;
        final long generation;
        final String id;
        final int maxNodes;
        final LinkedHashMap<Integer, NodeRecord> nodes = new LinkedHashMap<>();
        final String packageName;
        final String sessionId;
        boolean truncated;
        final int windowId;

        Snapshot(
                String id,
                String sessionId,
                long generation,
                long expiresAtMillis,
                String packageName,
                int windowId,
                int maxNodes) {
            this.id = id;
            this.sessionId = sessionId;
            this.generation = generation;
            this.expiresAtMillis = expiresAtMillis;
            this.packageName = packageName;
            this.windowId = windowId;
            this.maxNodes = maxNodes;
        }

        JsonObject toJson() {
            JSONArray array = new JSONArray();
            for (NodeRecord node : nodes.values()) {
                array.put(node.json);
            }
            return new JsonObject()
                    .put("snapshot_id", id)
                    .put("service_session_id", sessionId)
                    .put("content_generation", generation)
                    .put("expires_at", Instant.ofEpochMilli(expiresAtMillis).toString())
                    .put("package", packageName)
                    .put("window_id", windowId)
                    .put("ui_tree_truncated", truncated)
                    .put("nodes", array);
        }
    }

    private static final class NodeRecord {
        final NodeIdentity identity;
        final JSONObject json;
        final int[] path;

        NodeRecord(int[] path, NodeIdentity identity, JSONObject json) {
            this.path = path;
            this.identity = identity;
            this.json = json;
        }

        static NodeRecord create(
                int index,
                int[] path,
                AccessibilityNodeInfo node,
                Rect bounds,
                Rect clickBounds,
                Rect longBounds,
                Rect scrollBounds) {
            boolean password = node.isPassword();
            JSONObject json =
                    new JsonObject()
                            .put("index", index)
                            .put("path", joinPath(path))
                            .put("text", password ? "" : truncate(string(node.getText())))
                            .put("desc", truncate(string(node.getContentDescription())))
                            .put("resource_id", truncate(string(node.getViewIdResourceName())))
                            .put("class_name", truncate(string(node.getClassName())))
                            .put("package_name", truncate(string(node.getPackageName())))
                            .put("bounds", rectJson(bounds))
                            .put("clickable", node.isClickable())
                            .put("long_clickable", node.isLongClickable())
                            .put("scrollable", node.isScrollable())
                            .put("focusable", node.isFocusable())
                            .put("focused", node.isFocused())
                            .put("editable", node.isEditable())
                            .put("password", password)
                            .put("enabled", node.isEnabled())
                            .put("checkable", node.isCheckable())
                            .put("selected", node.isSelected())
                            .put("checked", node.isCheckable() && node.isChecked())
                            .put("text_available", !password)
                            .put("desc_available", true)
                            .put("action_bounds", rectJson(clickBounds))
                            .put(
                                    "long_action_bounds",
                                    rectJson(longBounds != null ? longBounds : clickBounds))
                            .put("scroll_bounds", rectJson(scrollBounds));
            return new NodeRecord(path.clone(), NodeIdentity.from(node), json);
        }

        private static String joinPath(int[] path) {
            StringBuilder builder = new StringBuilder();
            for (int index = 0; index < path.length; index++) {
                if (index > 0) {
                    builder.append('/');
                }
                builder.append(path[index]);
            }
            return builder.toString();
        }

        private static String truncate(String value) {
            return value.length() <= 500 ? value : value.substring(0, 500);
        }
    }

    private static final class ResolvedNode {
        final JSONObject failure;
        final AccessibilityNodeInfo node;

        private ResolvedNode(AccessibilityNodeInfo node, JSONObject failure) {
            this.node = node;
            this.failure = failure;
        }

        static ResolvedNode success(AccessibilityNodeInfo node) {
            return new ResolvedNode(node, null);
        }

        static ResolvedNode failure(String code, String message) {
            return new ResolvedNode(null, ControlAccessibilityService.failure(code, message));
        }

        boolean ok() {
            return node != null;
        }
    }

    private static final class ScrollDispatch {
        final boolean accepted;
        final int actionId;
        final boolean actionAvailable;
        final Map<String, Integer> beforeAnchors;
        final JSONObject failure;
        final String packageName;
        final AccessibilityNodeInfo target;
        final int windowId;

        ScrollDispatch(
                boolean accepted,
                boolean actionAvailable,
                int actionId,
                String packageName,
                int windowId,
                AccessibilityNodeInfo target,
                Map<String, Integer> beforeAnchors,
                JSONObject failure) {
            this.accepted = accepted;
            this.actionAvailable = actionAvailable;
            this.actionId = actionId;
            this.packageName = packageName;
            this.windowId = windowId;
            this.target = target;
            this.beforeAnchors = beforeAnchors;
            this.failure = failure;
        }

        static ScrollDispatch failure(JSONObject failure) {
            return new ScrollDispatch(false, false, -1, "", -1, null, new HashMap<>(), failure);
        }

        static ScrollDispatch boundary(AccessibilityNodeInfo target, int actionId) {
            return new ScrollDispatch(
                    false,
                    false,
                    actionId,
                    string(target.getPackageName()),
                    target.getWindowId(),
                    target,
                    new HashMap<>(),
                    null);
        }
    }

    private static final class AnchorResult {
        final boolean atBoundary;
        final ScrollEvidence evidence;

        AnchorResult(ScrollEvidence evidence, boolean atBoundary) {
            this.evidence = evidence;
            this.atBoundary = atBoundary;
        }
    }

    private static final class ScrollSignal {
        final int deltaX;
        final int deltaY;
        final String packageName;
        final long sequence;
        final int windowId;

        ScrollSignal(
                long sequence, String packageName, int windowId, int deltaX, int deltaY) {
            this.sequence = sequence;
            this.packageName = packageName;
            this.windowId = windowId;
            this.deltaX = deltaX;
            this.deltaY = deltaY;
        }

        static ScrollSignal empty() {
            return new ScrollSignal(0, "", -1, 0, 0);
        }
    }
}
