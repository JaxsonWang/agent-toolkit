"""Command-line interface for verified ADB Android control."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Sequence

from .adb import AdbClient
from .companion import CompanionClient
from .controller import (
    AndroidController,
    DEFAULT_LONG_PRESS_DURATION_MS,
    KEY_EVENT_NAMES,
    MAX_CLIPBOARD_TEXT_CHARS,
    MAX_INPUT_TEXT_CHARS,
    MAX_REPLACE_TEXT_CHARS,
    validate_observed_node_target,
)
from .errors import ControlError
from .observation import NODE_WAIT_CONDITIONS, NodeSelector


DEFAULT_ARTIFACT_ROOT = Path.home() / ".adb-control" / "observations"
DEFAULT_COMPANION_APK = Path(__file__).resolve().parents[2] / "assets" / "adb-control-companion.apk"


class JsonArgumentParser(argparse.ArgumentParser):
    """Expose invalid invocation as the same JSON error contract as runtime failures."""

    def error(self, message: str) -> None:
        raise ControlError("INVALID_ARGUMENT", message, exit_code=2)


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(
        prog="adb_control.py",
        description=(
            "Control one exact Android device with Companion-first semantics and a verified "
            "ADB fallback."
        ),
    )
    parser.add_argument("--adb", help="Path to adb. Defaults to $ADB or PATH lookup.")
    parser.add_argument(
        "--serial",
        help="Exact adb serial. Defaults to $ANDROID_SERIAL or the sole ready device.",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=15.0,
        help="Default ADB command timeout (default: 15).",
    )
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        default=Path(os.environ.get("ADB_CONTROL_ARTIFACTS", DEFAULT_ARTIFACT_ROOT)),
        help="Observation artifact root.",
    )
    parser.add_argument(
        "--backend",
        choices=("auto", "companion", "adb"),
        default="auto",
        help="Execution backend policy (default: auto; Companion first, then ADB).",
    )
    parser.add_argument(
        "--root-policy",
        choices=("disabled", "allowed"),
        default="disabled",
        help="Optional typed Root operation policy (default: disabled).",
    )
    parser.add_argument("--compact", action="store_true", help="Emit compact JSON.")
    parser.add_argument("--version", action="version", version="adb-control-android 0.3.3")

    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("devices", help="List adb devices without selecting one.")
    commands.add_parser("capabilities", help="Describe supported and bounded capabilities.")
    commands.add_parser("status", help="Read device, display, foreground, and tool status.")
    commands.add_parser("companion-status", help="Inspect APK, Accessibility, and RPC status.")
    commands.add_parser(
        "pair-companion",
        help="Pair this host through the Companion shell-UID-only ContentProvider.",
    )
    install_companion = commands.add_parser(
        "install-companion",
        help="Install the bundled Companion APK and open its setup activity.",
    )
    install_companion.add_argument("--apk", type=Path, default=DEFAULT_COMPANION_APK)
    commands.add_parser(
        "open-companion-settings",
        help="Open Android Accessibility settings for explicit user enablement.",
    )

    observe = commands.add_parser(
        "observe",
        help="Capture Companion/ADB hierarchy nodes and an optional PNG.",
    )
    observe.add_argument("--screenshot", action="store_true", help="Attach and persist a PNG.")
    observe.add_argument("--max-nodes", type=int, default=500)
    observe.add_argument("--output", type=Path, help="New output directory; must not exist.")

    tap = commands.add_parser("tap", help="Tap an exact coordinate.")
    _add_point_arguments(tap)

    tap_area = commands.add_parser("tap-area", help="Tap the center of a rectangle.")
    _add_area_arguments(tap_area)

    tap_element = commands.add_parser(
        "tap-element",
        help="Execute a node click through the observation's owning backend.",
    )
    _add_observed_node_arguments(tap_element)

    long_press = commands.add_parser("long-press", help="Long-press an exact coordinate.")
    _add_point_arguments(long_press)
    long_press.add_argument(
        "--duration-ms",
        type=int,
        default=DEFAULT_LONG_PRESS_DURATION_MS,
    )

    long_element = commands.add_parser(
        "long-press-element",
        help="Execute a node long press through the observation's owning backend.",
    )
    _add_observed_node_arguments(long_element)

    swipe = commands.add_parser("swipe", help="Swipe between two exact coordinates.")
    swipe.add_argument("--x1", type=int, required=True)
    swipe.add_argument("--y1", type=int, required=True)
    swipe.add_argument("--x2", type=int, required=True)
    swipe.add_argument("--y2", type=int, required=True)
    swipe.add_argument("--duration-ms", type=int, default=500)
    _add_coordinate_contract(swipe)

    scroll = commands.add_parser("scroll", help="Scroll by content direction and verify motion.")
    scroll.add_argument("--direction", choices=("up", "down", "left", "right"), required=True)
    scroll.add_argument("--duration-ms", type=int, default=500)
    scroll.add_argument("--settle-ms", type=int, default=500)
    _add_optional_observed_node_arguments(scroll)

    input_text = commands.add_parser(
        "input-text",
        help="Insert bounded Unicode with Companion or safe ASCII with ADB.",
    )
    input_text.add_argument("--text", required=True)
    _add_optional_observed_node_arguments(input_text)

    replace_text = commands.add_parser(
        "replace-text",
        help="Atomically replace through Companion or use verified ADB safe ASCII.",
    )
    replace_text.add_argument("--text", required=True)
    replace_text.add_argument("--delete-count", type=int)
    replace_text.add_argument("--settle-ms", type=int, default=350)
    _add_optional_observed_node_arguments(replace_text)

    clear_text = commands.add_parser(
        "clear-text",
        help="Clear through Companion ACTION_SET_TEXT or verified ADB delete events.",
    )
    clear_text.add_argument("--delete-count", type=int)
    clear_text.add_argument("--settle-ms", type=int, default=350)
    _add_optional_observed_node_arguments(clear_text)

    paste_text = commands.add_parser(
        "paste-text",
        help="Paste bounded Unicode through Companion with clipboard restoration.",
    )
    paste_text.add_argument("--text", required=True)

    set_clipboard = commands.add_parser(
        "set-clipboard",
        help="Write text through the Companion ClipboardManager backend.",
    )
    set_clipboard.add_argument("--text", required=True)
    commands.add_parser(
        "get-clipboard",
        help="Read text through the Companion ClipboardManager backend.",
    )

    press_key = commands.add_parser("press-key", help="Send an allowlisted Android key event.")
    press_key.add_argument("--key", choices=tuple(sorted(KEY_EVENT_NAMES)), required=True)

    launch = commands.add_parser("launch-app", help="Launch a package, component, or URI.")
    launch.add_argument("--package")
    launch.add_argument("--activity", help="Exact PACKAGE/ACTIVITY component.")
    launch.add_argument("--uri")

    wait_text = commands.add_parser(
        "wait-text",
        help="Wait for text through Companion events or ADB hierarchy polling.",
    )
    wait_text.add_argument("--text", required=True)
    wait_text.add_argument("--timeout-ms", type=int, default=10_000)
    wait_text.add_argument(
        "--match",
        choices=("contains", "exact", "prefix", "regex"),
        default="contains",
    )
    wait_text.add_argument(
        "--exclude-desc",
        action="store_true",
        help="Match text only, excluding content-desc.",
    )

    wait_package = commands.add_parser("wait-package", help="Wait for one foreground package.")
    wait_package.add_argument("--package", required=True)
    wait_package.add_argument("--timeout-ms", type=int, default=10_000)

    wait_node = commands.add_parser(
        "wait-node",
        help="Wait for one uniquely selected node to reach a state.",
    )
    _add_selector_arguments(wait_node)
    wait_node.add_argument(
        "--until",
        choices=tuple(sorted(NODE_WAIT_CONDITIONS)),
        default="present",
    )
    wait_node.add_argument("--timeout-ms", type=int, default=10_000)

    root_status = commands.add_parser(
        "root-status",
        help="Report Root policy; only --probe starts an explicit su authorization probe.",
    )
    root_status.add_argument("--probe", action="store_true")
    commands.add_parser(
        "root-diagnostics",
        help="Run a bounded, typed Root diagnostics operation inside the Companion.",
    )
    root_force_stop = commands.add_parser(
        "root-force-stop",
        help="Force-stop one exact package through the Companion Root provider.",
    )
    root_force_stop.add_argument("--package", required=True)
    commands.add_parser(
        "root-enable-companion-accessibility",
        help="Enable only the Companion Accessibility component through typed Root settings.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args: argparse.Namespace | None = None
    try:
        args = parser.parse_args(argv)
        if not math.isfinite(args.timeout_seconds) or args.timeout_seconds <= 0:
            raise ControlError(
                "INVALID_ARGUMENT",
                "timeout-seconds must be a positive finite number.",
                {"timeout_seconds": args.timeout_seconds},
                exit_code=2,
            )
        node_selector = _validate_node_selector_arguments(args)
        if args.command == "capabilities":
            result = capabilities()
        else:
            adb = AdbClient(adb_path=args.adb, timeout_seconds=args.timeout_seconds)
            if args.command == "devices":
                result = {
                    "ok": True,
                    "tool": "devices",
                    "devices": [device.to_dict() for device in adb.list_devices()],
                }
            else:
                serial = adb.resolve_serial(args.serial)
                companion = CompanionClient(adb, serial, timeout_seconds=args.timeout_seconds)
                controller = AndroidController(
                    adb,
                    serial,
                    args.artifacts_dir,
                    companion=companion,
                    backend_policy=args.backend,
                    root_policy=args.root_policy,
                )
                result = dispatch(controller, args, node_selector)
    except ControlError as failure:
        _print_json(failure.to_dict(), compact=bool(getattr(args, "compact", False)))
        return failure.exit_code
    except KeyboardInterrupt:
        _print_json(
            {"ok": False, "code": "INTERRUPTED", "message": "Operation interrupted."},
            compact=bool(getattr(args, "compact", False)),
        )
        return 130
    except Exception as failure:  # Keep unexpected failures visible and structured.
        _print_json(
            {
                "ok": False,
                "code": "UNEXPECTED_ERROR",
                "message": f"{failure.__class__.__name__}: {failure}",
            },
            compact=bool(getattr(args, "compact", False)),
        )
        return 1
    _print_json(result, compact=bool(args.compact))
    return 0 if result.get("ok", False) else 5


def dispatch(
    controller: AndroidController,
    args: argparse.Namespace,
    node_selector: NodeSelector | None,
) -> dict[str, Any]:
    command = args.command
    if command == "status":
        return controller.status()
    if command == "companion-status":
        return controller.companion_status()
    if command == "pair-companion":
        return controller.pair_companion()
    if command == "install-companion":
        return controller.install_companion(args.apk)
    if command == "open-companion-settings":
        return controller.open_companion_settings()
    if command == "observe":
        return controller.observe(
            include_screenshot=args.screenshot,
            max_nodes=args.max_nodes,
            output_directory=args.output,
        )
    if command == "tap":
        return controller.tap(
            x=args.x,
            y=args.y,
            coordinate_space=args.coordinate_space,
            observation_path=args.observation,
        )
    if command == "tap-area":
        return controller.tap_area(
            x1=args.x1,
            y1=args.y1,
            x2=args.x2,
            y2=args.y2,
            coordinate_space=args.coordinate_space,
            observation_path=args.observation,
        )
    if command == "tap-element":
        return controller.tap_element(args.observation, args.index, node_selector)
    if command == "long-press":
        return controller.long_press(
            x=args.x,
            y=args.y,
            duration_ms=args.duration_ms,
            coordinate_space=args.coordinate_space,
            observation_path=args.observation,
        )
    if command == "long-press-element":
        return controller.long_press_element(
            args.observation,
            args.index,
            node_selector,
        )
    if command == "swipe":
        return controller.swipe(
            x1=args.x1,
            y1=args.y1,
            x2=args.x2,
            y2=args.y2,
            duration_ms=args.duration_ms,
            coordinate_space=args.coordinate_space,
            observation_path=args.observation,
        )
    if command == "scroll":
        return controller.scroll(
            args.direction,
            args.duration_ms,
            args.settle_ms,
            args.observation,
            args.index,
            node_selector,
        )
    if command == "input-text":
        return controller.input_text(
            args.text,
            args.observation,
            args.index,
            node_selector,
        )
    if command == "replace-text":
        return controller.replace_text(
            args.text,
            delete_count=args.delete_count,
            settle_ms=args.settle_ms,
            observation_path=args.observation,
            index=args.index,
            selector=node_selector,
        )
    if command == "clear-text":
        return controller.clear_text(
            delete_count=args.delete_count,
            settle_ms=args.settle_ms,
            observation_path=args.observation,
            index=args.index,
            selector=node_selector,
        )
    if command == "paste-text":
        return controller.paste_text(args.text)
    if command == "set-clipboard":
        return controller.set_clipboard(args.text)
    if command == "get-clipboard":
        return controller.get_clipboard()
    if command == "press-key":
        return controller.press_key(args.key)
    if command == "launch-app":
        return controller.launch_app(
            package=args.package,
            activity=args.activity,
            uri=args.uri,
        )
    if command == "wait-text":
        return controller.wait_text(
            args.text,
            timeout_ms=args.timeout_ms,
            match_mode=args.match,
            include_desc=not args.exclude_desc,
        )
    if command == "wait-package":
        return controller.wait_package(args.package, args.timeout_ms)
    if command == "wait-node":
        if node_selector is None:
            raise ControlError(
                "INVALID_SELECTOR",
                "wait-node requires at least one selector field.",
                exit_code=2,
            )
        return controller.wait_node(node_selector, args.until, args.timeout_ms)
    if command == "root-status":
        return controller.root_status(probe=args.probe)
    if command == "root-diagnostics":
        return controller.root_diagnostics()
    if command == "root-force-stop":
        return controller.root_force_stop(args.package)
    if command == "root-enable-companion-accessibility":
        return controller.root_enable_companion_accessibility()
    raise ControlError("UNKNOWN_COMMAND", f"Unknown command: {command}", exit_code=2)


def capabilities() -> dict[str, Any]:
    return {
        "ok": True,
        "tool": "capabilities",
        "capabilities": {
            "observe": {
                "status": "supported",
                "backends": [
                    "companion_accessibility",
                    "uiautomator",
                    "window_view_dump",
                ],
                "note": (
                    "The window-view fallback preserves structure, IDs, bounds, and state "
                    "but not text/content-desc."
                ),
            },
            "tap_and_gestures": {
                "status": "supported",
                "backends": ["companion_gesture", "adb_input"],
            },
            "node_actions": {
                "status": "supported",
                "backends": ["companion_native_action", "adb_live_match_coordinate"],
                "selectors": [
                    "resource_id",
                    "text",
                    "desc",
                    "class_name",
                    "package_name",
                ],
                "note": (
                    "The observation backend exclusively owns its node reference. Exact "
                    "selectors must resolve to one node."
                ),
            },
            "node_wait": {
                "status": "supported",
                "backends": ["companion_accessibility_event", "adb_hierarchy_polling"],
                "conditions": sorted(NODE_WAIT_CONDITIONS),
            },
            "scroll": {
                "status": "supported",
                "backends": ["companion_scroll_event", "adb_anchor_verification"],
                "note": (
                    "Boundary and motion can remain unknown when UIAutomator exposes no "
                    "stable anchors."
                ),
            },
            "ascii_text": {
                "status": "supported",
                "backends": ["companion_accessibility", "adb_input_text"],
                "maximum_chars": MAX_INPUT_TEXT_CHARS,
            },
            "unicode_text": {
                "status": "supported_with_companion",
                "maximum_replace_chars": MAX_REPLACE_TEXT_CHARS,
                "note": (
                    "Use an IME or Accessibility companion for Chinese, emoji, and atomic "
                    "replacement."
                ),
            },
            "clipboard_paste": {
                "status": "supported_with_companion",
                "maximum_chars": MAX_CLIPBOARD_TEXT_CHARS,
                "note": "Pure ADB remains unavailable as a reliable clipboard fallback.",
            },
            "root": {
                "status": "optional_typed_operations",
                "default_policy": "disabled",
                "operations": [
                    "status_probe",
                    "bounded_diagnostics",
                    "force_stop_package",
                    "enable_companion_accessibility",
                ],
            },
        },
    }


def _add_point_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--x", type=int, required=True)
    parser.add_argument("--y", type=int, required=True)
    _add_coordinate_contract(parser)


def _add_area_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--x1", type=int, required=True)
    parser.add_argument("--y1", type=int, required=True)
    parser.add_argument("--x2", type=int, required=True)
    parser.add_argument("--y2", type=int, required=True)
    _add_coordinate_contract(parser)


def _add_coordinate_contract(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--coordinate-space",
        choices=("screen", "screenshot"),
        default="screen",
    )
    parser.add_argument(
        "--observation",
        type=Path,
        help="Required when coordinate-space is screenshot.",
    )


def _add_observed_node_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--observation", type=Path, required=True)
    parser.add_argument("--index", type=int)
    _add_selector_arguments(parser)


def _add_optional_observed_node_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--observation", type=Path)
    parser.add_argument("--index", type=int)
    _add_selector_arguments(parser)


def _add_selector_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--node-resource-id")
    parser.add_argument("--node-text")
    parser.add_argument("--node-desc")
    parser.add_argument("--node-class-name")
    parser.add_argument("--node-package-name")


def _selector_from_args(args: argparse.Namespace) -> NodeSelector | None:
    values = {
        "resource_id": getattr(args, "node_resource_id", None),
        "text": getattr(args, "node_text", None),
        "desc": getattr(args, "node_desc", None),
        "class_name": getattr(args, "node_class_name", None),
        "package_name": getattr(args, "node_package_name", None),
    }
    return NodeSelector(**values) if any(value is not None for value in values.values()) else None


def _validate_node_selector_arguments(args: argparse.Namespace) -> NodeSelector | None:
    commands = {
        "tap-element",
        "long-press-element",
        "scroll",
        "input-text",
        "replace-text",
        "clear-text",
        "wait-node",
    }
    if args.command not in commands:
        return None
    selector = _selector_from_args(args)
    if args.command == "wait-node":
        if selector is None:
            raise ControlError(
                "INVALID_SELECTOR",
                "wait-node requires at least one selector field.",
                exit_code=2,
            )
        return selector
    validate_observed_node_target(args.observation, args.index, selector)
    return selector


def _print_json(value: dict[str, Any], *, compact: bool) -> None:
    if compact:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    else:
        text = json.dumps(value, ensure_ascii=False, indent=2)
    print(text, flush=True)


if __name__ == "__main__":
    sys.exit(main())
