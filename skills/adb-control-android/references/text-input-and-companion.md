# Text, selection and clipboard contract

## Companion path

Companion operates on the focused editable node or a node from a valid Companion snapshot.

`input-text`:

1. validate editable/enabled node;
2. read current UTF-16 text and `textSelectionStart`/`textSelectionEnd`;
3. build the complete replacement around the selection;
4. perform `ACTION_SET_TEXT`;
5. move the cursor with `ACTION_SET_SELECTION`;
6. refresh and verify readback.

If cursor/selection or the original text is unavailable, including password fields with redacted text, it returns `TEXT_SELECTION_UNAVAILABLE` instead of guessing an append position. The same rule applies to `paste-text`.

`replace-text` and `clear-text` perform atomic `ACTION_SET_TEXT` with exact readback. Password fields use bounded evidence because Android may hide their value.

`paste-text` first applies the same selection-aware direct plan. Only when `ACTION_SET_TEXT` is explicitly rejected does it:

1. snapshot the prior clipboard when readable;
2. write a temporary sensitive clip with a unique label;
3. perform `ACTION_PASTE`;
4. verify expected readback;
5. restore the prior clipboard only if the temporary label is still current.

If another app or the user changes the clipboard, Companion does not overwrite that newer content. A restoration or paste ambiguity becomes `ACTION_OUTCOME_UNKNOWN`.

## Limits

```text
input-text: 1000 characters
replace-text: 4000 characters
paste-text/set-clipboard: 20000 characters
```

Host enforces limits before backend selection; the APK enforces the same limits again at the RPC boundary.

## Pure ADB fallback

ADB `input text` is limited to:

```text
ASCII letters, digits, spaces, and .,/ @ _ + - : = ! ?
```

Spaces are encoded as `%s`. Each remote shell argument is quoted without using a host shell.

ADB replacement requires readable UIAutomator text, verified clear, safe-ASCII input, and exact re-observation. Password fields require a bounded delete count before deletion can be attempted, and their readback may remain unknown. Window View Dump textless nodes cannot prove clear or replacement.

Pure ADB has no stable cross-version clipboard write contract; clipboard and Unicode paste require Companion.
