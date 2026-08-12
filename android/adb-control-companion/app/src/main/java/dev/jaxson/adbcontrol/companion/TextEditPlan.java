package dev.jaxson.adbcontrol.companion;

final class TextEditPlan {
    final int cursor;
    final String replacement;

    private TextEditPlan(String replacement, int cursor) {
        this.replacement = replacement;
        this.cursor = cursor;
    }

    static TextEditPlan insert(
            boolean password,
            String current,
            int selectionStart,
            int selectionEnd,
            String text) {
        if (password
                || selectionStart < 0
                || selectionEnd < selectionStart
                || selectionEnd > current.length()) {
            return null;
        }
        return new TextEditPlan(
                current.substring(0, selectionStart)
                        + text
                        + current.substring(selectionEnd),
                selectionStart + text.length());
    }
}
