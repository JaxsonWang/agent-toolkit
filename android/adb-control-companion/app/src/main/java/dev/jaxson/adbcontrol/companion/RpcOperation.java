package dev.jaxson.adbcontrol.companion;

import java.util.HashMap;
import java.util.Map;

enum RpcOperation {
    HELLO("hello"),
    ROOT_STATUS("root_status"),
    ROOT_DIAGNOSTICS("root_diagnostics"),
    ROOT_FORCE_STOP("root_force_stop"),
    ROOT_ENABLE_ACCESSIBILITY("root_enable_accessibility"),
    OBSERVE("observe"),
    TAP("tap"),
    LONG_PRESS("long_press"),
    SWIPE("swipe"),
    TAP_ELEMENT("tap_element"),
    LONG_PRESS_ELEMENT("long_press_element"),
    SCROLL("scroll"),
    INPUT_TEXT("input_text"),
    REPLACE_TEXT("replace_text"),
    CLEAR_TEXT("clear_text"),
    PASTE_TEXT("paste_text"),
    SET_CLIPBOARD("set_clipboard"),
    GET_CLIPBOARD("get_clipboard"),
    PRESS_KEY("press_key"),
    WAIT_TEXT("wait_text"),
    WAIT_NODE("wait_node"),
    WAIT_PACKAGE("wait_package");

    private static final Map<String, RpcOperation> BY_WIRE_NAME = new HashMap<>();

    static {
        for (RpcOperation operation : values()) {
            BY_WIRE_NAME.put(operation.wireName, operation);
        }
    }

    final String wireName;

    RpcOperation(String wireName) {
        this.wireName = wireName;
    }

    static RpcOperation fromWireName(String value) {
        return BY_WIRE_NAME.get(value);
    }
}
