---
name: adb-control-android
description: Observe and control an Android phone, tablet, TV, emulator, or other exact device connected through ADB. Use for Companion-first semantic Accessibility actions, verified UI snapshots, element taps and long presses, gestures, scrolling, Unicode text editing, clipboard paste, event-driven waits, app launches, key events, Companion APK setup, pure-ADB fallback when the APK is absent, and explicit optional typed Root enhancements. Also use when stale observations, multiple devices, backend sessions, or action outcomes must fail visibly.
---

# Android Control

Use the host entry point. It emits JSON on success and failure, binds every action to one exact ADB serial, prefers the Companion APK, and retains pure ADB as the fallback.

```bash
python3 "$SKILL_ROOT/scripts/adb_control.py" --serial SERIAL status
```

## Backend workflow

1. Run `devices`, then `status`. With multiple ready devices, pass the exact `--serial SERIAL` on every device command.
2. Leave `--backend auto` unless the user requests a backend. Auto sends the real operation to Companion first and uses ADB only when the endpoint is unavailable before that request is sent.
3. If the user requests Companion setup, run `install-companion`, then `open-companion-settings`. The install command also pairs this host through an ADB-shell-UID-only provider. The user must enable Accessibility unless an explicitly authorized Root operation does it.
4. Run `observe` before element actions. Persist `artifacts.observation`, `backend`, `backend_context`, and either the exact `index` or an exact node selector.
5. Use the same backend that created the observation. Never execute a Companion node through ADB or an ADB node through Companion.
6. Verify state-changing actions with `wait-node`, `wait-text`, `wait-package`, or a new observation. After `ACTION_OUTCOME_UNKNOWN`, observe again before considering a retry.

Read [references/command-reference.md](references/command-reference.md) for commands and [references/observation-contract.md](references/observation-contract.md) for snapshot freshness.

## Companion setup

```bash
python3 "$SKILL_ROOT/scripts/adb_control.py" --serial SERIAL install-companion
python3 "$SKILL_ROOT/scripts/adb_control.py" --serial SERIAL open-companion-settings
python3 "$SKILL_ROOT/scripts/adb_control.py" --serial SERIAL companion-status
```

Use `pair-companion` after the user resets pairing in the APK. Do not install the APK, open settings, or change Accessibility state unless the user requested setup or authorized the device configuration change.

Companion provides native `ACTION_CLICK`, `ACTION_LONG_CLICK`, `ACTION_SET_TEXT`, selection-aware Unicode insertion, clipboard restoration, Accessibility gestures, scroll-event/anchor/boundary evidence, screenshots on Android 11+, and event-driven waits. If it is absent, ADB still provides observation, coordinates, gestures, safe-ASCII input, app launch, key events, and polling waits.

## Root policy

Root is optional, executes inside the Companion, and defaults to disabled:

```text
--root-policy disabled
--root-policy allowed
```

`root-status` without `--probe` starts no `su` process. An explicit probe is:

```bash
python3 "$SKILL_ROOT/scripts/adb_control.py" \
  --serial SERIAL --root-policy allowed root-status --probe
```

Only use typed Root commands: `root-status`, `root-diagnostics`, `root-force-stop`, and `root-enable-companion-accessibility`. Never add or invoke an arbitrary model-facing Root shell command. Treat UID 0 and SELinux context as separate evidence. Read [references/root-policy.md](references/root-policy.md).

The APK main screen exposes the same explicit Root probe, bounded diagnostics, and Companion Accessibility enablement. Opening the APK never starts `su`; operate those buttons only when the Root action is explicit.

## Guardrails

- Treat `SERIAL`, observation path, index, package, component, URI, coordinates, text, APK path, backend policy, and Root policy as explicit inputs.
- Do not guess a device among multiple ready devices.
- Do not reuse nodes after `SNAPSHOT_EXPIRED`, `COMPANION_SESSION_CHANGED`, `STALE_NODE`, `STALE_FOREGROUND`, `STALE_DISPLAY`, `IDENTITY_CHANGED`, or `AMBIGUOUS_NODE`.
- Node selectors use exact field matching and must resolve to exactly one node; never choose the first ambiguous match.
- A Companion protocol mismatch is a response, not an unavailable endpoint, so it must fail without ADB fallback.
- Auto fallback is allowed only when Companion is unreachable before an action request is sent. Never fallback after an action response or post-send transport failure.
- Keep text within the enforced limits: `input-text` 1000, `replace-text` 4000, clipboard/paste 20000 characters.
- Pure ADB accepts only the documented safe-ASCII subset. Unicode and reliable paste require Companion.
- Installation, Accessibility enablement, Root probing, force-stop, and other device changes must be explicit and visible.
