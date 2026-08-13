package dev.jaxson.adbcontrol.companion;

import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import org.json.JSONObject;

final class RpcDispatcher {
    private static final RootProvider ROOT = new RootProvider();

    private RpcDispatcher() {}

    static JSONObject dispatch(Context context, String operation, JSONObject params) {
        RpcOperation requested = RpcOperation.fromWireName(operation);
        if (requested == null) {
            return failure("UNKNOWN_OPERATION", "Unsupported Companion operation.");
        }
        ControlAccessibilityService service = ControlAccessibilityService.current();
        switch (requested) {
            case HELLO:
                return hello(context, service);
            case ROOT_STATUS:
                return ROOT.probe();
            case ROOT_DIAGNOSTICS:
                return ROOT.diagnostics();
            case ROOT_FORCE_STOP:
                String packageName = params.optString("package", "");
                if (context.getPackageName().equals(packageName)) {
                    return failure(
                            "INVALID_PACKAGE",
                            "The Companion cannot force-stop itself while reporting a result.");
                }
                return ROOT.forceStop(packageName);
            case ROOT_ENABLE_ACCESSIBILITY:
                return ROOT.enableAccessibility();
            default:
                if (service == null) {
                    return failure(
                        "ACCESSIBILITY_UNAVAILABLE",
                        "Enable the ADB Control Companion Accessibility service.");
                }
                return accessibility(service, requested, params);
        }
    }

    private static JSONObject accessibility(
            ControlAccessibilityService service,
            RpcOperation operation,
            JSONObject params) {
        switch (operation) {
            case OBSERVE:
                return service.observe(
                        params.optInt("max_nodes", 120),
                        params.optBoolean("include_screenshot", false));
            case TAP:
                return service.tap(params.optInt("x"), params.optInt("y"), 50);
            case LONG_PRESS:
                return service.longPress(
                        params.optInt("x"),
                        params.optInt("y"),
                        params.optInt("duration_ms", 800));
            case SWIPE:
                return service.swipe(
                        params.optInt("x1"),
                        params.optInt("y1"),
                        params.optInt("x2"),
                        params.optInt("y2"),
                        params.optInt("duration_ms", 500));
            case TAP_ELEMENT:
                return service.tapElement(NodeRequest.from(params));
            case LONG_PRESS_ELEMENT:
                return service.longPressElement(NodeRequest.from(params));
            case SCROLL:
                return service.scroll(
                        params.optString("direction", ""), nodeRequest(params));
            case INPUT_TEXT:
                return textWithin(
                        params.optString("text", ""),
                        TextLimits.INPUT,
                        false,
                        () ->
                                service.inputText(
                                        params.optString("text", ""), nodeRequest(params)));
            case REPLACE_TEXT:
                return textWithin(
                        params.optString("text", ""),
                        TextLimits.REPLACE,
                        true,
                        () ->
                                service.replaceText(
                                        params.optString("text", ""), nodeRequest(params)));
            case CLEAR_TEXT:
                return service.replaceText("", nodeRequest(params));
            case PASTE_TEXT:
                return textWithin(
                        params.optString("text", ""),
                        TextLimits.CLIPBOARD,
                        true,
                        () -> service.pasteText(params.optString("text", "")));
            case SET_CLIPBOARD:
                return textWithin(
                        params.optString("text", ""),
                        TextLimits.CLIPBOARD,
                        true,
                        () -> service.setClipboard(params.optString("text", "")));
            case GET_CLIPBOARD:
                return service.getClipboardText();
            case PRESS_KEY:
                return service.pressKey(params.optString("key", ""));
            case WAIT_TEXT:
                return service.waitText(
                        params.optString("text", ""),
                        params.optInt("timeout_ms", 10_000),
                        params.optString("match", "contains"),
                        params.optBoolean("include_desc", true));
            case WAIT_NODE:
                return service.waitNode(
                        params.optJSONObject("selector"),
                        params.optString("until", "present"),
                        params.optInt("timeout_ms", 10_000));
            case WAIT_PACKAGE:
                return service.waitPackage(
                        params.optString("package", ""),
                        params.optInt("timeout_ms", 10_000));
            default:
                return failure("UNKNOWN_OPERATION", "Unsupported Companion operation.");
        }
    }

    private static JSONObject hello(
            Context context,
            ControlAccessibilityService service) {
        String version;
        try {
            version =
                    context.getPackageManager()
                            .getPackageInfo(context.getPackageName(), 0)
                            .versionName;
        } catch (PackageManager.NameNotFoundException failure) {
            throw new IllegalStateException("Own package metadata is unavailable.", failure);
        }
        boolean accessibility = service != null;
        return new JsonObject()
                .put("ok", true)
                .put("protocol_version", CompanionServer.PROTOCOL_VERSION)
                .put("companion_version", version)
                .put(
                        "service_session_id",
                        accessibility ? service.sessionId() : JSONObject.NULL)
                .put(
                        "capabilities",
                        new JsonObject()
                                .put("accessibility", accessibility)
                                .put("gestures", accessibility)
                                .put("screenshot", accessibility && Build.VERSION.SDK_INT >= 30)
                                .put("clipboard", accessibility)
                                .put("ime", false)
                                .put("root", false)
                                .put("root_supported", true));
    }

    private static NodeRequest nodeRequest(JSONObject params) {
        return params.has("snapshot_id") ? NodeRequest.from(params) : null;
    }

    private static JSONObject textWithin(
            String text,
            int maximum,
            boolean allowEmpty,
            JsonAction action) {
        String violation = TextLimits.violation(text, maximum, allowEmpty);
        if ("INVALID_TEXT".equals(violation)) {
            return failure("INVALID_TEXT", "Text must not be empty.");
        }
        if ("TEXT_TOO_LONG".equals(violation)) {
            return failure("TEXT_TOO_LONG", "Text exceeds the operation limit.")
                    .put("chars", TextLimits.characters(text))
                    .put("maximum", maximum);
        }
        return action.run();
    }

    private static JsonObject failure(String code, String message) {
        return new JsonObject().put("ok", false).put("code", code).put("message", message);
    }

    private interface JsonAction {
        JSONObject run();
    }
}
