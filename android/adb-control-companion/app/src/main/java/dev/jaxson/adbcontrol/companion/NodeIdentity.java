package dev.jaxson.adbcontrol.companion;

import android.os.Build;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.Objects;

final class NodeIdentity {
    private final String className;
    private final String description;
    private final String packageName;
    private final boolean password;
    private final String text;
    private final String uniqueId;
    private final String viewId;
    private final int windowId;

    NodeIdentity(
            String uniqueId,
            int windowId,
            String packageName,
            String className,
            String viewId,
            String text,
            String description,
            boolean password) {
        this.uniqueId = uniqueId;
        this.windowId = windowId;
        this.packageName = packageName;
        this.className = className;
        this.viewId = viewId;
        this.text = text;
        this.description = description;
        this.password = password;
    }

    static NodeIdentity from(AccessibilityNodeInfo node) {
        String uniqueId = Build.VERSION.SDK_INT >= 33 ? string(node.getUniqueId()) : "";
        return new NodeIdentity(
                uniqueId,
                node.getWindowId(),
                string(node.getPackageName()),
                string(node.getClassName()),
                string(node.getViewIdResourceName()),
                node.isPassword() ? "" : string(node.getText()),
                string(node.getContentDescription()),
                node.isPassword());
    }

    boolean matches(NodeIdentity other) {
        return windowId == other.windowId
                && password == other.password
                && packageName.equals(other.packageName)
                && className.equals(other.className)
                && uniqueId.equals(other.uniqueId)
                && viewId.equals(other.viewId)
                && text.equals(other.text)
                && description.equals(other.description);
    }

    private static String string(CharSequence value) {
        return Objects.toString(value, "");
    }
}
