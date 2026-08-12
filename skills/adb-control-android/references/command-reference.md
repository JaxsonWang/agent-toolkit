# Command reference

Command results and errors are JSON; `--help` and `--version` use argparse plain text.
Global options precede the subcommand:

```bash
python3 scripts/adb_control.py \
  --adb ADB_PATH \
  --serial SERIAL \
  --timeout-seconds 15 \
  --artifacts-dir DIRECTORY \
  --backend auto \
  --root-policy disabled \
  --compact \
  COMMAND
```

## Global policies

- `--backend auto`: Companion first; ADB only if Companion is unavailable before request transmission.
- `--backend companion`: require Companion and active Accessibility.
- `--backend adb`: pure ADB GUI control.
- `--root-policy disabled|allowed`: applies only to typed Root commands.

## Device and Companion

```bash
python3 scripts/adb_control.py devices
python3 scripts/adb_control.py capabilities
python3 scripts/adb_control.py --serial SERIAL status
python3 scripts/adb_control.py --serial SERIAL companion-status
python3 scripts/adb_control.py --serial SERIAL install-companion
python3 scripts/adb_control.py --serial SERIAL install-companion --apk APK_PATH
python3 scripts/adb_control.py --serial SERIAL pair-companion
python3 scripts/adb_control.py --serial SERIAL open-companion-settings
```

`install-companion` uses the bundled `assets/adb-control-companion.apk` by default. It installs, shell-UID-pairs, and opens the APK activity. Accessibility enablement remains a separate explicit operation.

## Observe

```bash
python3 scripts/adb_control.py --serial SERIAL observe \
  --max-nodes 500 \
  --screenshot \
  --output NEW_DIRECTORY
```

When `--screenshot` is requested, the command succeeds only after the PNG is attached and persisted.

`--output` must not already exist. Auto backend order:

```text
Companion Accessibility → UIAutomator → Window View Dump
```

## Coordinates and gestures

```bash
python3 scripts/adb_control.py --serial SERIAL tap --x X --y Y
python3 scripts/adb_control.py --serial SERIAL tap-area \
  --x1 X1 --y1 Y1 --x2 X2 --y2 Y2
python3 scripts/adb_control.py --serial SERIAL long-press \
  --x X --y Y --duration-ms 800
python3 scripts/adb_control.py --serial SERIAL swipe \
  --x1 X1 --y1 Y1 --x2 X2 --y2 Y2 --duration-ms 500
```

Screenshot coordinate form:

```bash
python3 scripts/adb_control.py --serial SERIAL tap \
  --coordinate-space screenshot \
  --observation OBSERVATION_JSON \
  --x X --y Y
```

Coordinate gesture results echo the normalized screen `point`, `start`/`end`, area, and duration
that were actually sent, regardless of whether Companion or ADB executed the action.

## Node actions

```bash
python3 scripts/adb_control.py --serial SERIAL tap-element \
  --observation OBSERVATION_JSON --index INDEX

python3 scripts/adb_control.py --serial SERIAL long-press-element \
  --observation OBSERVATION_JSON --index INDEX
```

Instead of `--index`, node actions and targeted text/scroll commands accept one exact selector composed from:

```text
--node-resource-id RESOURCE_ID
--node-text TEXT
--node-desc CONTENT_DESCRIPTION
--node-class-name CLASS_NAME
--node-package-name PACKAGE
```

Example:

```bash
python3 scripts/adb_control.py --serial SERIAL tap-element \
  --observation OBSERVATION_JSON \
  --node-resource-id PACKAGE:id/submit \
  --node-text Submit
```

Provide exactly one of `--index` or a selector. Selector fields use exact matching and must resolve to one node; zero matches return `NODE_NOT_FOUND`, and multiple matches return `AMBIGUOUS_NODE` without executing an action. A truncated stored observation returns `UI_TREE_TRUNCATED` because it cannot prove selector uniqueness; use an explicit `--index` or capture a complete observation. ADB still requires the live revalidation hierarchy to be complete before executing any indexed or selected node action.

The observation backend owns the node reference. Cross-backend node execution returns `CROSS_BACKEND_NODE`.

## Scroll

```bash
python3 scripts/adb_control.py --serial SERIAL scroll --direction down
python3 scripts/adb_control.py --serial SERIAL scroll \
  --direction down \
  --observation OBSERVATION_JSON \
  --index INDEX
```

Directions are content directions: `up`, `down`, `left`, `right`.

Companion verifies a scroll from a matching scroll event first, then unique node-anchor motion, and finally directional-action boundary state. Evidence includes `moved`, `at_boundary`, `verified_by`, deltas, `DIRECTION_MISMATCH`, and `ACTION_OUTCOME_UNKNOWN`. ADB requires at least two directionally consistent live anchors and returns `OUTCOME_UNKNOWN` when that evidence is absent.

## Text and clipboard

```bash
python3 scripts/adb_control.py --serial SERIAL input-text --text TEXT
python3 scripts/adb_control.py --serial SERIAL input-text \
  --text TEXT --observation OBSERVATION_JSON --index INDEX

python3 scripts/adb_control.py --serial SERIAL replace-text --text TEXT
python3 scripts/adb_control.py --serial SERIAL replace-text \
  --text TEXT --observation OBSERVATION_JSON --index INDEX

python3 scripts/adb_control.py --serial SERIAL clear-text
python3 scripts/adb_control.py --serial SERIAL clear-text \
  --observation OBSERVATION_JSON --index INDEX

python3 scripts/adb_control.py --serial SERIAL paste-text --text TEXT
python3 scripts/adb_control.py --serial SERIAL set-clipboard --text TEXT
python3 scripts/adb_control.py --serial SERIAL get-clipboard
```

Limits:

```text
input-text: 1000
replace-text: 4000
paste-text/set-clipboard: 20000
```

ADB fallback accepts only safe ASCII. Clipboard operations require Companion.

## Key, launch and waits

```bash
python3 scripts/adb_control.py --serial SERIAL press-key --key BACK

python3 scripts/adb_control.py --serial SERIAL launch-app --package PACKAGE
python3 scripts/adb_control.py --serial SERIAL launch-app --activity PACKAGE/ACTIVITY
python3 scripts/adb_control.py --serial SERIAL launch-app --uri URI

python3 scripts/adb_control.py --serial SERIAL wait-text \
  --text TEXT --match contains --timeout-ms 10000
python3 scripts/adb_control.py --serial SERIAL wait-package \
  --package PACKAGE --timeout-ms 10000

python3 scripts/adb_control.py --serial SERIAL wait-node \
  --node-resource-id PACKAGE:id/submit \
  --until enabled \
  --timeout-ms 10000
```

`press-key` results echo the normalized `key` on both Companion and ADB execution paths.

`launch-app` returns `LAUNCH_FAILED` unless Android reports a successful `am start -W` or launcher event.

Text match modes: `contains`, `exact`, `prefix`, `regex`.

`wait-node` selectors are exact and unique. Conditions are `present`, `absent`, `enabled`, `disabled`, `checked`, `unchecked`, `selected`, `unselected`, `focused`, and `unfocused`. `checked`/`unchecked` require a checkable node. A truncated hierarchy cannot prove selector uniqueness or any selected-node condition; the existing bounded wait continues and returns `TIMEOUT` with `ui_tree_truncated: true` if no complete hierarchy is observed. Companion waits on Accessibility events; ADB uses bounded hierarchy polling.

## Typed Root operations

No probe:

```bash
python3 scripts/adb_control.py --serial SERIAL root-status
```

Explicit operations:

```bash
python3 scripts/adb_control.py --serial SERIAL \
  --root-policy allowed root-status --probe

python3 scripts/adb_control.py --serial SERIAL \
  --root-policy allowed root-diagnostics

python3 scripts/adb_control.py --serial SERIAL \
  --root-policy allowed root-force-stop --package PACKAGE

python3 scripts/adb_control.py --serial SERIAL \
  --root-policy allowed root-enable-companion-accessibility
```

There is no arbitrary Root shell command.
