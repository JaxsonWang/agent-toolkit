package dev.jaxson.adbcontrol.companion;

final class TextLimits {
    static final int CLIPBOARD = 20_000;
    static final int INPUT = 1_000;
    static final int REPLACE = 4_000;

    private TextLimits() {}

    static String violation(String text, int maximum, boolean allowEmpty) {
        if (!allowEmpty && text.isEmpty()) {
            return "INVALID_TEXT";
        }
        return characters(text) > maximum ? "TEXT_TOO_LONG" : null;
    }

    static int characters(String text) {
        return text.codePointCount(0, text.length());
    }
}
