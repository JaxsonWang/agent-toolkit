package dev.jaxson.adbcontrol.companion;

import java.util.Locale;
import org.json.JSONObject;

final class NodeSelector {
    private static final String[] FIELDS = {
        "resource_id", "text", "desc", "class_name", "package_name"
    };

    private final JSONObject values;

    private NodeSelector(JSONObject values) {
        this.values = values;
    }

    static NodeSelector from(JSONObject source) {
        if (source == null) {
            return null;
        }
        JsonObject values = new JsonObject();
        for (String field : FIELDS) {
            if (!source.has(field)) {
                continue;
            }
            String value = source.optString(field, "");
            if (value.isEmpty()) {
                return null;
            }
            values.put(field, value);
        }
        return values.length() == 0 ? null : new NodeSelector(values);
    }

    boolean matches(JSONObject node) {
        for (String field : FIELDS) {
            if (values.has(field)
                    && !values.optString(field).equals(node.optString(field, ""))) {
                return false;
            }
        }
        return true;
    }

    JSONObject toJson() {
        return values;
    }

    static boolean validCondition(String condition) {
        switch (condition.toLowerCase(Locale.ROOT)) {
            case "present":
            case "absent":
            case "enabled":
            case "disabled":
            case "checked":
            case "unchecked":
            case "selected":
            case "unselected":
            case "focused":
            case "unfocused":
                return true;
            default:
                return false;
        }
    }

    static Boolean conditionMet(JSONObject node, String condition) {
        if ("absent".equals(condition)) {
            return node == null;
        }
        if (node == null) {
            return false;
        }
        switch (condition) {
            case "present":
                return true;
            case "enabled":
                return node.optBoolean("enabled", true);
            case "disabled":
                return !node.optBoolean("enabled", true);
            case "checked":
            case "unchecked":
                if (!node.optBoolean("checkable", false)) {
                    return null;
                }
                boolean checked = node.optBoolean("checked", false);
                return "checked".equals(condition) ? checked : !checked;
            case "selected":
                return node.optBoolean("selected", false);
            case "unselected":
                return !node.optBoolean("selected", false);
            case "focused":
                return node.optBoolean("focused", false);
            case "unfocused":
                return !node.optBoolean("focused", false);
            default:
                return false;
        }
    }

    static boolean hasCompleteEvidence(JSONObject node, String condition, boolean treeTruncated) {
        return !("absent".equals(condition) && node == null && treeTruncated);
    }
}
