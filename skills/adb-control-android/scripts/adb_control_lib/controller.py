"""Verified Android UI workflows composed from deterministic ADB primitives."""

from __future__ import annotations

import re
import statistics
import time
from pathlib import Path
from typing import Any, Iterable

from .adb import AdbClient, DisplayInfo, ForegroundInfo
from .companion import (
    COMPANION_BACKEND,
    CompanionClient,
    CompanionObservationCapture,
    CompanionUnavailable,
    companion_node_params,
)
from .errors import ControlError
from .observation import (
    NODE_WAIT_CONDITIONS,
    NodeSelector,
    Observation,
    ObservationCapture,
    Rect,
    UiNode,
    node_condition_met,
    select_unique_node,
    unique_nodes_by_anchor,
)


SAFE_ADB_TEXT_PATTERN = re.compile(r"^[A-Za-z0-9 .,/@_+\-:=!?]*$")
MAX_INPUT_TEXT_CHARS = 1_000
MAX_REPLACE_TEXT_CHARS = 4_000
MAX_CLIPBOARD_TEXT_CHARS = 20_000
DEFAULT_LONG_PRESS_DURATION_MS = 800
SUPPORTED_DIRECTIONS = {"up", "down", "left", "right"}
BACKEND_POLICIES = {"auto", "companion", "adb"}
ROOT_POLICIES = {"disabled", "allowed"}
KEY_EVENT_NAMES = {
    "BACK": "KEYCODE_BACK",
    "HOME": "KEYCODE_HOME",
    "ENTER": "KEYCODE_ENTER",
    "RECENTS": "KEYCODE_APP_SWITCH",
    "MENU": "KEYCODE_MENU",
    "ESCAPE": "KEYCODE_ESCAPE",
    "DEL": "KEYCODE_DEL",
    "FORWARD_DEL": "KEYCODE_FORWARD_DEL",
    "DPAD_UP": "KEYCODE_DPAD_UP",
    "DPAD_DOWN": "KEYCODE_DPAD_DOWN",
    "DPAD_LEFT": "KEYCODE_DPAD_LEFT",
    "DPAD_RIGHT": "KEYCODE_DPAD_RIGHT",
    "DPAD_CENTER": "KEYCODE_DPAD_CENTER",
    "VOLUME_UP": "KEYCODE_VOLUME_UP",
    "VOLUME_DOWN": "KEYCODE_VOLUME_DOWN",
    "VOLUME_MUTE": "KEYCODE_VOLUME_MUTE",
    "POWER": "KEYCODE_POWER",
}


class AndroidController:
    """High-level ADB controller with observation freshness validation."""

    def __init__(
        self,
        adb: AdbClient,
        serial: str,
        artifact_root: Path,
        *,
        companion: CompanionClient | None = None,
        backend_policy: str = "auto",
        root_policy: str = "disabled",
    ) -> None:
        if backend_policy not in BACKEND_POLICIES:
            raise ControlError(
                "INVALID_BACKEND_POLICY",
                "backend policy must be auto, companion, or adb.",
                exit_code=2,
            )
        if root_policy not in ROOT_POLICIES:
            raise ControlError(
                "INVALID_ROOT_POLICY",
                "root policy must be disabled or allowed.",
                exit_code=2,
            )
        self.adb = adb
        self.serial = serial
        self.capture = ObservationCapture(adb, artifact_root)
        self.companion = companion
        self.companion_capture = (
            CompanionObservationCapture(adb, companion, artifact_root)
            if companion is not None
            else None
        )
        self.backend_policy = backend_policy
        self.root_policy = root_policy

    def status(self) -> dict[str, Any]:
        display = self.adb.display_info(self.serial)
        foreground = self.adb.foreground_info(self.serial)
        properties = {
            "manufacturer": self.adb.get_prop(self.serial, "ro.product.manufacturer"),
            "model": self.adb.get_prop(self.serial, "ro.product.model"),
            "device": self.adb.get_prop(self.serial, "ro.product.device"),
            "android_version": self.adb.get_prop(self.serial, "ro.build.version.release"),
            "sdk": self.adb.get_prop(self.serial, "ro.build.version.sdk"),
            "abi": self.adb.get_prop(self.serial, "ro.product.cpu.abi"),
        }
        shell_identity = self.adb.shell(self.serial, ["id"], check=False).text.strip()
        available_commands = {}
        for command in ("uiautomator", "screencap", "input"):
            result = self.adb.shell(
                self.serial,
                ["sh", "-c", f"command -v {command}"],
                check=False,
            )
            available_commands[command] = result.text.strip() or None
        accessibility = self.adb.shell(
            self.serial,
            ["dumpsys", "accessibility"],
            timeout_seconds=10,
            check=False,
        ).text
        window_help = self.adb.shell(
            self.serial,
            ["cmd", "window", "help"],
            timeout_seconds=10,
            check=False,
        ).text
        companion_status = (
            self.companion.status().to_dict()
            if self.companion is not None
            else {
                "installed": False,
                "accessibility_enabled": False,
                "reachable": False,
                "unavailable_reason": "Companion client is not configured.",
            }
        )
        return {
            "ok": True,
            "tool": "status",
            "serial": self.serial,
            "properties": properties,
            "shell_identity": shell_identity,
            "display": display.to_dict(),
            "foreground": foreground.to_dict(),
            "commands": available_commands,
            "observation_backends": {
                "companion_accessibility": companion_status,
                "uiautomator": {
                    "installed": bool(available_commands["uiautomator"]),
                    "ui_automation_active": bool(
                        re.search(r"(?m)^Ui Automation\[", accessibility)
                    ),
                },
                "window_view_dump": {
                    "available": "dump-visible-window-views" in window_help,
                    "text_available": False,
                    "content_desc_available": False,
                },
            },
        }

    def observe(
        self,
        *,
        include_screenshot: bool,
        max_nodes: int,
        output_directory: Path | None,
    ) -> dict[str, Any]:
        if output_directory is not None and output_directory.expanduser().exists():
            raise ControlError(
                "ARTIFACT_DIRECTORY_EXISTS",
                "Observation output directory already exists; choose a new path.",
                {"path": str(output_directory.expanduser())},
                exit_code=2,
            )
        if self.backend_policy != "adb" and self.companion_capture is not None:
            try:
                return self.companion_capture.capture(
                    self.serial,
                    include_screenshot=include_screenshot,
                    max_nodes=max_nodes,
                    output_directory=output_directory,
                ).to_dict()
            except CompanionUnavailable as failure:
                if self.backend_policy == "companion":
                    raise self._companion_unavailable(failure) from failure
        elif self.backend_policy == "companion":
            raise ControlError(
                "COMPANION_UNAVAILABLE",
                "Companion backend was required but no host client is configured.",
                exit_code=5,
            )
        return self.capture.capture(
            self.serial,
            include_screenshot=include_screenshot,
            max_nodes=max_nodes,
            output_directory=output_directory,
            persist=True,
        ).to_dict()

    def tap(
        self,
        *,
        x: int,
        y: int,
        coordinate_space: str,
        observation_path: Path | None,
    ) -> dict[str, Any]:
        (point,) = self._resolve_points(
            ((x, y),),
            coordinate_space,
            observation_path,
        )
        companion = self._try_companion_action(
            "tap",
            {"x": point[0], "y": point[1]},
            tool="tap",
        )
        if companion is not None:
            return {**companion, "point": {"x": point[0], "y": point[1]}}
        self.adb.shell(self.serial, ["input", "tap", str(point[0]), str(point[1])])
        return self._delivered_result("tap", point={"x": point[0], "y": point[1]})

    def tap_area(
        self,
        *,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        coordinate_space: str,
        observation_path: Path | None,
    ) -> dict[str, Any]:
        if x2 <= x1 or y2 <= y1:
            raise ControlError(
                "INVALID_AREA",
                "tap-area requires x2 > x1 and y2 > y1.",
                exit_code=2,
            )
        first, second = self._resolve_points(
            ((x1, y1), (x2, y2)),
            coordinate_space,
            observation_path,
        )
        center = ((first[0] + second[0]) // 2, (first[1] + second[1]) // 2)
        companion = self._try_companion_action(
            "tap",
            {"x": center[0], "y": center[1]},
            tool="tap_area",
        )
        if companion is not None:
            return {
                **companion,
                "area": {
                    "x1": first[0],
                    "y1": first[1],
                    "x2": second[0],
                    "y2": second[1],
                },
                "point": {"x": center[0], "y": center[1]},
            }
        self.adb.shell(self.serial, ["input", "tap", str(center[0]), str(center[1])])
        return self._delivered_result(
            "tap_area",
            area={"x1": first[0], "y1": first[1], "x2": second[0], "y2": second[1]},
            point={"x": center[0], "y": center[1]},
        )

    def tap_element(
        self,
        observation_path: Path,
        index: int | None,
        selector: NodeSelector | None = None,
    ) -> dict[str, Any]:
        observation, target_index = self._load_observed_target(
            observation_path,
            index,
            selector,
        )
        if observation.backend == COMPANION_BACKEND:
            return self._required_companion_node_action(
                "tap_element",
                observation,
                target_index,
            )
        live, node = self._validated_live_node(observation, target_index)
        target = node.action_bounds or node.bounds
        self.adb.shell(
            self.serial,
            ["input", "tap", str(target.center_x), str(target.center_y)],
        )
        return self._delivered_result(
            "tap_element",
            observation_id=observation.observation_id,
            live_observation_id=live.observation_id,
            index=target_index,
            matched_node=node.to_dict(),
            point={"x": target.center_x, "y": target.center_y},
            note="ADB delivered a coordinate tap; verify the resulting UI state.",
        )

    def long_press(
        self,
        *,
        x: int,
        y: int,
        duration_ms: int,
        coordinate_space: str,
        observation_path: Path | None,
    ) -> dict[str, Any]:
        duration = _bounded(duration_ms, 300, 3_000, "duration_ms")
        (point,) = self._resolve_points(
            ((x, y),),
            coordinate_space,
            observation_path,
        )
        companion = self._try_companion_action(
            "long_press",
            {"x": point[0], "y": point[1], "duration_ms": duration},
            tool="long_press",
        )
        if companion is not None:
            return {
                **companion,
                "point": {"x": point[0], "y": point[1]},
                "duration_ms": duration,
            }
        self.adb.shell(
            self.serial,
            [
                "input",
                "swipe",
                str(point[0]),
                str(point[1]),
                str(point[0]),
                str(point[1]),
                str(duration),
            ],
        )
        return self._delivered_result(
            "long_press",
            point={"x": point[0], "y": point[1]},
            duration_ms=duration,
        )

    def long_press_element(
        self,
        observation_path: Path,
        index: int | None,
        selector: NodeSelector | None = None,
    ) -> dict[str, Any]:
        observation, target_index = self._load_observed_target(
            observation_path,
            index,
            selector,
        )
        if observation.backend == COMPANION_BACKEND:
            return self._required_companion_node_action(
                "long_press_element",
                observation,
                target_index,
            )
        live, node = self._validated_live_node(observation, target_index)
        target = node.long_action_bounds or node.action_bounds or node.bounds
        self.adb.shell(
            self.serial,
            [
                "input",
                "swipe",
                str(target.center_x),
                str(target.center_y),
                str(target.center_x),
                str(target.center_y),
                str(DEFAULT_LONG_PRESS_DURATION_MS),
            ],
        )
        return self._delivered_result(
            "long_press_element",
            observation_id=observation.observation_id,
            live_observation_id=live.observation_id,
            index=target_index,
            matched_node=node.to_dict(),
            point={"x": target.center_x, "y": target.center_y},
            duration_ms=DEFAULT_LONG_PRESS_DURATION_MS,
            note="ADB delivered a stationary swipe; verify the resulting UI state.",
        )

    def swipe(
        self,
        *,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration_ms: int,
        coordinate_space: str,
        observation_path: Path | None,
    ) -> dict[str, Any]:
        duration = _bounded(duration_ms, 100, 3_000, "duration_ms")
        if (x1, y1) == (x2, y2):
            raise ControlError(
                "INVALID_SWIPE",
                "swipe start and end points must differ; use long-press for a stationary gesture.",
                exit_code=2,
            )
        start, end = self._resolve_points(
            ((x1, y1), (x2, y2)),
            coordinate_space,
            observation_path,
        )
        if start == end:
            raise ControlError(
                "INVALID_SWIPE",
                "swipe start and end points must differ; use long-press for a stationary gesture.",
                exit_code=2,
            )
        companion = self._try_companion_action(
            "swipe",
            {
                "x1": start[0],
                "y1": start[1],
                "x2": end[0],
                "y2": end[1],
                "duration_ms": duration,
            },
            tool="swipe",
        )
        if companion is not None:
            return {
                **companion,
                "start": {"x": start[0], "y": start[1]},
                "end": {"x": end[0], "y": end[1]},
                "duration_ms": duration,
            }
        self.adb.shell(
            self.serial,
            [
                "input",
                "swipe",
                str(start[0]),
                str(start[1]),
                str(end[0]),
                str(end[1]),
                str(duration),
            ],
        )
        return self._delivered_result(
            "swipe",
            start={"x": start[0], "y": start[1]},
            end={"x": end[0], "y": end[1]},
            duration_ms=duration,
        )

    def scroll(
        self,
        direction: str,
        duration_ms: int,
        settle_ms: int,
        observation_path: Path | None = None,
        index: int | None = None,
        selector: NodeSelector | None = None,
    ) -> dict[str, Any]:
        normalized = _direction(direction)
        duration = _bounded(duration_ms, 100, 3_000, "duration_ms")
        settle = _bounded(settle_ms, 100, 5_000, "settle_ms")
        requested_observation, target_index = self._load_optional_observed_target(
            observation_path,
            index,
            selector,
        )
        if requested_observation is not None:
            if requested_observation.backend == COMPANION_BACKEND:
                return self._required_companion_node_action(
                    "scroll",
                    requested_observation,
                    target_index,
                    {"direction": normalized},
                )
        else:
            companion = self._try_companion_action(
                "scroll",
                {"direction": normalized},
                tool="scroll",
            )
            if companion is not None:
                return companion
        target_details: dict[str, Any] | None = None
        if requested_observation is not None:
            before, node = self._validated_live_node(requested_observation, target_index)
            bounds = node.scroll_bounds or (node.bounds if node.scrollable else None)
            if bounds is None:
                raise ControlError(
                    "SCROLL_TARGET_UNAVAILABLE",
                    "The selected node has no scrollable self or ancestor bounds.",
                    {"index": target_index, "node": node.to_dict()},
                    exit_code=4,
                )
            target_details = {
                "observation_id": requested_observation.observation_id,
                "index": target_index,
                "matched_node": node.to_dict(),
            }
        else:
            before = self.capture.capture(
                self.serial,
                include_screenshot=False,
                max_nodes=500,
                persist=False,
            )
            bounds = self._scroll_bounds(before)
        start, end = scroll_gesture(bounds, normalized)
        self.adb.shell(
            self.serial,
            [
                "input",
                "swipe",
                str(start[0]),
                str(start[1]),
                str(end[0]),
                str(end[1]),
                str(duration),
            ],
        )
        time.sleep(settle / 1_000)
        after = self.capture.capture(
            self.serial,
            include_screenshot=False,
            max_nodes=500,
            persist=False,
        )
        verification = infer_scroll_movement(before, after, bounds, normalized)
        result = {
            "ok": verification["status"] == "MOVED",
            "tool": "scroll",
            "serial": self.serial,
            "direction": normalized,
            "executor": "adb_input_swipe",
            "gesture": {
                "start": {"x": start[0], "y": start[1]},
                "end": {"x": end[0], "y": end[1]},
                "duration_ms": duration,
            },
            "bounds": bounds.to_dict(),
            "target": target_details,
            "before": {
                "foreground": before.foreground.to_dict(),
                "xml_sha256": before.xml_sha256,
            },
            "after": {
                "foreground": after.foreground.to_dict(),
                "xml_sha256": after.xml_sha256,
            },
            "verification": verification,
        }
        if not result["ok"]:
            result["code"] = verification["status"]
            result["message"] = verification["message"]
        return _with_target_context(result, requested_observation, target_index)

    def input_text(
        self,
        text: str,
        observation_path: Path | None = None,
        index: int | None = None,
        selector: NodeSelector | None = None,
    ) -> dict[str, Any]:
        _validate_text_length(text, MAX_INPUT_TEXT_CHARS, "input-text", allow_empty=False)
        observation, target_index = self._load_optional_observed_target(
            observation_path,
            index,
            selector,
        )
        if observation is not None:
            if observation.backend == COMPANION_BACKEND:
                return self._required_companion_node_action(
                    "input_text",
                    observation,
                    target_index,
                    {"text": text},
                )
        else:
            companion = self._try_companion_action(
                "input_text",
                {"text": text},
                tool="input_text",
            )
            if companion is not None:
                return companion
        return _with_target_context(
            self._input_text_adb(text, observation, target_index),
            observation,
            target_index,
        )

    def clear_text(
        self,
        *,
        delete_count: int | None = None,
        settle_ms: int = 350,
        observation_path: Path | None = None,
        index: int | None = None,
        selector: NodeSelector | None = None,
    ) -> dict[str, Any]:
        _validate_clear_parameters(delete_count, settle_ms)
        observation, target_index = self._load_optional_observed_target(
            observation_path,
            index,
            selector,
        )
        if observation is not None:
            if observation.backend == COMPANION_BACKEND:
                return self._required_companion_node_action(
                    "clear_text",
                    observation,
                    target_index,
                )
        else:
            companion = self._try_companion_action("clear_text", {}, tool="clear_text")
            if companion is not None:
                return companion
        result, _ = self._clear_text_adb(
            delete_count=delete_count,
            settle_ms=settle_ms,
            observation=observation,
            index=target_index,
        )
        return _with_target_context(result, observation, target_index)

    def replace_text(
        self,
        text: str,
        *,
        delete_count: int | None,
        settle_ms: int,
        observation_path: Path | None = None,
        index: int | None = None,
        selector: NodeSelector | None = None,
    ) -> dict[str, Any]:
        _validate_text_length(text, MAX_REPLACE_TEXT_CHARS, "replace-text", allow_empty=True)
        _validate_clear_parameters(delete_count, settle_ms)
        observation, target_index = self._load_optional_observed_target(
            observation_path,
            index,
            selector,
        )
        if observation is not None:
            if observation.backend == COMPANION_BACKEND:
                return self._required_companion_node_action(
                    "replace_text",
                    observation,
                    target_index,
                    {"text": text},
                )
        else:
            companion = self._try_companion_action(
                "replace_text",
                {"text": text},
                tool="replace_text",
            )
            if companion is not None:
                return companion
        encoded = encode_adb_input_text(text) if text else None
        # Keep the composite operation on one executor; verified clear is sufficient
        # to deliver the pre-encoded text without another target lookup.
        cleared, target = self._clear_text_adb(
            delete_count=delete_count,
            settle_ms=settle_ms,
            observation=observation,
            index=target_index,
        )
        if not cleared.get("ok"):
            result = {
                "ok": False,
                "tool": "replace_text",
                "serial": self.serial,
                "code": "REPLACE_ABORTED",
                "message": (
                    "Replacement stopped because clearing the focused field was not verified."
                ),
                "clear": cleared,
                "input": None,
                "verified": False,
            }
            return _with_target_context(result, observation, target_index)
        if encoded is None:
            result = {
                "ok": True,
                "tool": "replace_text",
                "serial": self.serial,
                "method": "CLEAR_ONLY",
                "clear": cleared,
                "input": None,
                "verified": True,
                "observed_text": "",
                "note": "Replacement was completed by the verified clear operation.",
            }
            return _with_target_context(result, observation, target_index)
        typed = self._deliver_adb_text(text, encoded)
        time.sleep(settle_ms / 1_000)
        after = self._focused_editable_observation()
        verified = _same_text_target(target, after) and not after.password and after.text == text
        result = {
            "ok": verified,
            "tool": "replace_text",
            "serial": self.serial,
            "method": "CLEAR_THEN_ADB_INPUT_TEXT",
            "clear": cleared,
            "input": typed,
            "verified": verified,
            "observed_text": after.text,
            "note": "Replacement is limited to readable fields and bounded safe ASCII.",
            **(
                {}
                if verified
                else {
                    "code": "REPLACE_VERIFICATION_FAILED",
                    "message": (
                        "Text delivery completed, but the same focused field was not "
                        "re-observed with the requested value."
                    ),
                }
            ),
        }
        return _with_target_context(result, observation, target_index)

    def paste_text(self, text: str) -> dict[str, Any]:
        _validate_text_length(text, MAX_CLIPBOARD_TEXT_CHARS, "paste-text", allow_empty=True)
        companion = self._try_companion_action(
            "paste_text",
            {"text": text},
            tool="paste_text",
        )
        if companion is not None:
            return companion
        raise ControlError(
            "CLIPBOARD_BACKEND_UNAVAILABLE",
            "Pure ADB has no stable cross-version clipboard write API. Use input-text for safe "
            "ASCII or add an Accessibility/IME companion for Unicode paste.",
            {"chars": len(text)},
            exit_code=5,
        )

    def set_clipboard(self, text: str) -> dict[str, Any]:
        _validate_text_length(
            text,
            MAX_CLIPBOARD_TEXT_CHARS,
            "set-clipboard",
            allow_empty=True,
        )
        return self._require_companion_action(
            "set_clipboard",
            {"text": text},
            tool="set_clipboard",
        )

    def get_clipboard(self) -> dict[str, Any]:
        return self._require_companion_action("get_clipboard", {}, tool="get_clipboard")

    def press_key(self, key: str) -> dict[str, Any]:
        normalized = key.strip().upper()
        keycode = KEY_EVENT_NAMES.get(normalized)
        if keycode is None:
            raise ControlError(
                "UNSUPPORTED_KEY",
                "Unsupported key name.",
                {"key": key, "supported": sorted(KEY_EVENT_NAMES)},
                exit_code=2,
            )
        if normalized in {"BACK", "HOME", "RECENTS"}:
            companion = self._try_companion_action(
                "press_key",
                {"key": normalized},
                tool="press_key",
            )
            if companion is not None:
                return {**companion, "key": normalized}
        self.adb.shell(self.serial, ["input", "keyevent", keycode])
        return self._delivered_result("press_key", key=normalized, keycode=keycode)

    def launch_app(
        self,
        *,
        package: str | None,
        activity: str | None,
        uri: str | None,
    ) -> dict[str, Any]:
        provided = [
            (name, value)
            for name, value in (("package", package), ("activity", activity), ("uri", uri))
            if value is not None
        ]
        if len(provided) != 1:
            raise ControlError(
                "INVALID_LAUNCH_TARGET",
                "Provide exactly one of --package, --activity, or --uri.",
                exit_code=2,
            )
        kind, raw_target = provided[0]
        target = raw_target.strip()
        if not target:
            raise ControlError(
                "INVALID_LAUNCH_TARGET",
                f"--{kind} must not be empty.",
                exit_code=2,
            )
        if kind == "activity":
            command = ["am", "start", "-W", "-n", target]
            method = "AM_START_ACTIVITY"
        elif kind == "uri":
            command = ["am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", target]
            method = "AM_START_URI"
        else:
            command = [
                "monkey",
                "-p",
                target,
                "-c",
                "android.intent.category.LAUNCHER",
                "1",
            ]
            method = "MONKEY_LAUNCHER"
        result = self.adb.shell(self.serial, command, timeout_seconds=30)
        output = (result.text + "\n" + result.error_text).strip()
        started = (
            "Events injected: 1" in output
            if method == "MONKEY_LAUNCHER"
            else "Status: ok" in output
        )
        if not started:
            return {
                "ok": False,
                "tool": "launch_app",
                "serial": self.serial,
                "code": "LAUNCH_FAILED",
                "message": "Android did not report that the launch target started.",
                "method": method,
                "target": target,
                "output": output[-2_000:],
            }
        return self._delivered_result(
            "launch_app",
            method=method,
            target=target,
            output=output[-2_000:],
        )

    def wait_text(
        self,
        text: str,
        *,
        timeout_ms: int,
        match_mode: str,
        include_desc: bool,
    ) -> dict[str, Any]:
        needle = text
        if not needle:
            raise ControlError("INVALID_TEXT", "wait-text requires non-empty text.", exit_code=2)
        mode = match_mode.strip().lower()
        if mode not in {"contains", "exact", "prefix", "regex"}:
            raise ControlError(
                "INVALID_MATCH_MODE",
                "match must be contains, exact, prefix, or regex.",
                exit_code=2,
            )
        regex = None
        if mode == "regex":
            try:
                regex = re.compile(needle)
            except re.error as failure:
                raise ControlError(
                    "INVALID_REGEX",
                    f"Invalid regular expression: {failure}",
                    exit_code=2,
                ) from failure
        timeout = _bounded(timeout_ms, 500, 60_000, "timeout_ms")
        companion = self._try_companion_action(
            "wait_text",
            {
                "text": needle,
                "timeout_ms": timeout,
                "match": mode,
                "include_desc": include_desc,
            },
            tool="wait_text",
            timeout_seconds=timeout / 1_000 + 3,
        )
        if companion is not None:
            return companion
        deadline = time.monotonic() + timeout / 1_000
        attempts = 0
        while True:
            attempts += 1
            observation = self.capture.capture(
                self.serial,
                include_screenshot=False,
                max_nodes=500,
                persist=False,
            )
            if not observation.text_available:
                raise ControlError(
                    "TEXT_OBSERVATION_UNAVAILABLE",
                    "The active Android hierarchy backend does not expose text or content "
                    "descriptions.",
                    {"backend": observation.backend},
                    exit_code=5,
                )
            for node in observation.nodes:
                values = [node.text]
                if include_desc:
                    values.append(node.desc)
                if any(_text_matches(value, needle, mode, regex) for value in values):
                    return {
                        "ok": True,
                        "tool": "wait_text",
                        "serial": self.serial,
                        "attempts": attempts,
                        "matched_node": node.to_dict(),
                        "foreground": observation.foreground.to_dict(),
                        "note": (
                            "wait-text does not publish an actionable observation; run observe "
                            "before a node action."
                        ),
                    }
            if time.monotonic() >= deadline:
                return {
                    "ok": False,
                    "tool": "wait_text",
                    "serial": self.serial,
                    "code": "TIMEOUT",
                    "message": f"Timed out waiting for text: {needle}",
                    "attempts": attempts,
                }
            time.sleep(0.35)

    def wait_package(self, package: str, timeout_ms: int) -> dict[str, Any]:
        target = package.strip()
        if not target:
            raise ControlError(
                "INVALID_PACKAGE",
                "wait-package requires a package name.",
                exit_code=2,
            )
        timeout = _bounded(timeout_ms, 500, 60_000, "timeout_ms")
        companion = self._try_companion_action(
            "wait_package",
            {"package": target, "timeout_ms": timeout},
            tool="wait_package",
            timeout_seconds=timeout / 1_000 + 3,
        )
        if companion is not None:
            return companion
        deadline = time.monotonic() + timeout / 1_000
        attempts = 0
        last = ForegroundInfo(package="", component="")
        while True:
            attempts += 1
            last = self.adb.foreground_info(self.serial)
            if last.package == target:
                return {
                    "ok": True,
                    "tool": "wait_package",
                    "serial": self.serial,
                    "package": target,
                    "component": last.component,
                    "attempts": attempts,
                }
            if time.monotonic() >= deadline:
                return {
                    "ok": False,
                    "tool": "wait_package",
                    "serial": self.serial,
                    "code": "TIMEOUT",
                    "message": f"Timed out waiting for package: {target}",
                    "last_foreground": last.to_dict(),
                    "attempts": attempts,
                }
            time.sleep(0.35)

    def wait_node(
        self,
        selector: NodeSelector,
        condition: str,
        timeout_ms: int,
    ) -> dict[str, Any]:
        normalized = condition.strip().lower()
        if normalized not in NODE_WAIT_CONDITIONS:
            raise ControlError(
                "INVALID_NODE_CONDITION",
                "Unsupported node wait condition.",
                {"condition": condition, "supported": sorted(NODE_WAIT_CONDITIONS)},
                exit_code=2,
            )
        timeout = _bounded(timeout_ms, 500, 60_000, "timeout_ms")
        companion = self._try_companion_action(
            "wait_node",
            {
                "selector": selector.to_dict(),
                "until": normalized,
                "timeout_ms": timeout,
            },
            tool="wait_node",
            timeout_seconds=timeout / 1_000 + 3,
        )
        if companion is not None:
            return companion

        deadline = time.monotonic() + timeout / 1_000
        attempts = 0
        matched: UiNode | None = None
        while True:
            attempts += 1
            observation = self.capture.capture(
                self.serial,
                include_screenshot=False,
                max_nodes=500,
                persist=False,
            )
            _validate_selector_capabilities(observation, selector)
            matches = [node for node in observation.nodes if selector.matches(node)]
            if len(matches) > 1:
                raise ControlError(
                    "AMBIGUOUS_NODE",
                    "The selector matches multiple live nodes.",
                    {
                        "selector": selector.to_dict(),
                        "match_count": len(matches),
                        "candidates": [node.to_dict() for node in matches[:10]],
                    },
                    exit_code=4,
                )
            matched = matches[0] if matches else None
            condition_met = node_condition_met(matched, normalized)
            evidence_complete = not observation.truncated
            if condition_met and evidence_complete:
                return {
                    "ok": True,
                    "tool": "wait_node",
                    "serial": self.serial,
                    "selector": selector.to_dict(),
                    "condition": normalized,
                    "attempts": attempts,
                    "matched_node": matched.to_dict() if matched else None,
                    "foreground": observation.foreground.to_dict(),
                    "note": (
                        "wait-node does not publish an actionable observation; run observe "
                        "before a node action."
                    ),
                }
            if time.monotonic() >= deadline:
                return {
                    "ok": False,
                    "tool": "wait_node",
                    "serial": self.serial,
                    "code": "TIMEOUT",
                    "message": (
                        "Timed out because the UI tree remained truncated; selector "
                        "uniqueness and the node condition were not proven."
                        if not evidence_complete
                        else "Timed out waiting for the selected node condition."
                    ),
                    "selector": selector.to_dict(),
                    "condition": normalized,
                    "attempts": attempts,
                    "matched_node": matched.to_dict() if matched else None,
                    "ui_tree_truncated": observation.truncated,
                }
            time.sleep(0.35)

    def companion_status(self) -> dict[str, Any]:
        if self.companion is None:
            raise ControlError(
                "COMPANION_CLIENT_UNAVAILABLE",
                "The host Companion client is not configured.",
                exit_code=3,
            )
        return {
            "ok": True,
            "tool": "companion_status",
            "serial": self.serial,
            "backend_policy": self.backend_policy,
            "companion": self.companion.status().to_dict(),
        }

    def install_companion(self, apk: Path) -> dict[str, Any]:
        if self.companion is None:
            raise ControlError(
                "COMPANION_CLIENT_UNAVAILABLE",
                "The host Companion client is not configured.",
                exit_code=3,
            )
        return self.companion.install(apk)

    def pair_companion(self) -> dict[str, Any]:
        if self.companion is None:
            raise ControlError(
                "COMPANION_CLIENT_UNAVAILABLE",
                "The host Companion client is not configured.",
                exit_code=3,
            )
        return {
            "ok": True,
            "tool": "pair_companion",
            "serial": self.serial,
            "pairing": self.companion.pair(),
        }

    def open_companion_settings(self) -> dict[str, Any]:
        if self.companion is None:
            raise ControlError(
                "COMPANION_CLIENT_UNAVAILABLE",
                "The host Companion client is not configured.",
                exit_code=3,
            )
        return self.companion.open_settings()

    def root_status(self, *, probe: bool) -> dict[str, Any]:
        if not probe:
            return {
                "ok": True,
                "tool": "root_status",
                "serial": self.serial,
                "root_policy": self.root_policy,
                "probed": False,
                "note": (
                    "No su process was started. Pass --probe with --root-policy allowed "
                    "to request the Root Manager decision explicitly."
                ),
            }
        return self._root_action("root_status", {}, tool="root_status")

    def root_diagnostics(self) -> dict[str, Any]:
        return self._root_action("root_diagnostics", {}, tool="root_diagnostics")

    def root_force_stop(self, package: str) -> dict[str, Any]:
        target = package.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.]+", target):
            raise ControlError(
                "INVALID_PACKAGE",
                "root-force-stop requires a valid Android package name.",
                {"package": package},
                exit_code=2,
            )
        return self._root_action(
            "root_force_stop",
            {"package": target},
            tool="root_force_stop",
        )

    def root_enable_companion_accessibility(self) -> dict[str, Any]:
        return self._root_action(
            "root_enable_accessibility",
            {},
            tool="root_enable_companion_accessibility",
        )

    def _resolve_points(
        self,
        points: tuple[tuple[int, int], ...],
        coordinate_space: str,
        observation_path: Path | None,
    ) -> tuple[tuple[int, int], ...]:
        space = coordinate_space.strip().lower()
        if space not in {"screen", "screenshot"}:
            raise ControlError(
                "INVALID_COORDINATE_SPACE",
                "coordinate-space must be screen or screenshot.",
                exit_code=2,
            )
        for x, y in points:
            if x < 0 or y < 0:
                raise ControlError(
                    "COORDINATE_OUT_OF_RANGE",
                    "Coordinate values must not be negative.",
                    {"x": x, "y": y},
                    exit_code=2,
                )
        if space == "screen":
            display = self.adb.display_info(self.serial)
            return tuple(validate_screen_point(x, y, display) for x, y in points)
        if observation_path is None:
            raise ControlError(
                "OBSERVATION_REQUIRED",
                "Screenshot coordinates require --observation.",
                exit_code=2,
            )
        observation = Observation.load(observation_path)
        if not observation.screenshot_width or not observation.screenshot_height:
            raise ControlError(
                "SCREENSHOT_NOT_AVAILABLE",
                "The observation has no screenshot coordinate space.",
                {"observation_id": observation.observation_id},
                exit_code=4,
            )
        for x, y in points:
            if (
                not 0 <= x < observation.screenshot_width
                or not 0 <= y < observation.screenshot_height
            ):
                raise ControlError(
                    "COORDINATE_OUT_OF_RANGE",
                    "Screenshot coordinate is outside the observation image.",
                    {
                        "x": x,
                        "y": y,
                        "width": observation.screenshot_width,
                        "height": observation.screenshot_height,
                    },
                    exit_code=2,
                )
        self._validate_observation_context(observation)
        resolved: list[tuple[int, int]] = []
        for x, y in points:
            screen_x = int(x * observation.display.width / observation.screenshot_width)
            screen_y = int(y * observation.display.height / observation.screenshot_height)
            resolved.append(validate_screen_point(screen_x, screen_y, observation.display))
        return tuple(resolved)

    def _validated_live_node(
        self,
        stored: Observation,
        index: int,
    ) -> tuple[Observation, UiNode]:
        if stored.serial != self.serial:
            raise ControlError(
                "OBSERVATION_DEVICE_MISMATCH",
                "Observation belongs to a different Android device.",
                {"observation_serial": stored.serial, "selected_serial": self.serial},
                exit_code=4,
            )
        target = stored.node(index)
        live = self.capture.capture(
            self.serial,
            include_screenshot=False,
            max_nodes=500,
            persist=False,
        )
        self._validate_same_window(stored, live)
        if live.truncated:
            raise ControlError(
                "UI_TREE_TRUNCATED",
                "The live UI tree is truncated, so node identity uniqueness "
                "cannot be proven.",
                {
                    "observation_id": stored.observation_id,
                    "live_observation_id": live.observation_id,
                    "index": index,
                },
                exit_code=4,
            )
        if target.identity_kind == "bounds" and stored.xml_sha256 != live.xml_sha256:
            raise ControlError(
                "STALE_NODE",
                "A bounds-only node cannot be safely reused after the UI hierarchy changed.",
                {"target": target.to_dict()},
                exit_code=4,
            )
        matched = match_live_node(target, live.nodes)
        if not matched.enabled:
            raise ControlError(
                "NODE_NOT_ACTIONABLE",
                "The matched node is disabled.",
                {"index": index, "node": matched.to_dict()},
                exit_code=4,
            )
        return live, matched

    def _validate_observation_context(self, observation: Observation) -> None:
        if observation.serial != self.serial:
            raise ControlError(
                "OBSERVATION_DEVICE_MISMATCH",
                "Observation belongs to a different Android device.",
                {
                    "observation_serial": observation.serial,
                    "selected_serial": self.serial,
                },
                exit_code=4,
            )
        display = self.adb.display_info(self.serial)
        if (
            display.width != observation.display.width
            or display.height != observation.display.height
            or display.rotation != observation.display.rotation
        ):
            raise ControlError(
                "STALE_DISPLAY",
                "Display size or rotation changed after the observation.",
                {
                    "observed": observation.display.to_dict(),
                    "current": display.to_dict(),
                },
                exit_code=4,
            )
        foreground = self.adb.foreground_info(self.serial)
        _validate_foreground(observation.foreground, foreground)

    def _validate_same_window(self, stored: Observation, live: Observation) -> None:
        _validate_foreground(stored.foreground, live.foreground)
        if (
            stored.display.width != live.display.width
            or stored.display.height != live.display.height
            or stored.display.rotation != live.display.rotation
        ):
            raise ControlError(
                "STALE_DISPLAY",
                "Display changed while revalidating the observation.",
                exit_code=4,
            )

    def _focused_editable_observation(self) -> UiNode:
        observation = self.capture.capture(
            self.serial,
            include_screenshot=False,
            max_nodes=500,
            persist=False,
        )
        focused = [
            node
            for node in observation.nodes
            if node.focused and node.editable and node.enabled
        ]
        if not focused:
            raise ControlError(
                "NO_FOCUSED_EDITABLE",
                "No focused editable UIAutomator node is available.",
                {"foreground": observation.foreground.to_dict()},
                exit_code=5,
            )
        if len(focused) > 1:
            raise ControlError(
                "AMBIGUOUS_FOCUS",
                "Multiple focused editable nodes were reported; observe and resolve the UI state.",
                {"nodes": [node.to_dict() for node in focused]},
                exit_code=5,
            )
        return focused[0]

    def _input_text_adb(
        self,
        text: str,
        observation: Observation | None,
        index: int | None,
    ) -> dict[str, Any]:
        encoded = encode_adb_input_text(text)
        target = self._resolve_text_target(observation, index)
        before = self._focus_text_target(target, index)
        result = self._deliver_adb_text(text, encoded)
        result["focused_node"] = before.to_dict()
        return result

    def _deliver_adb_text(self, text: str, encoded: str) -> dict[str, Any]:
        self.adb.shell(self.serial, ["input", "text", encoded])
        return self._delivered_result(
            "input_text",
            chars=len(text),
            method="ADB_INPUT_TEXT",
            verified=False,
            note=(
                "ASCII text was delivered to the currently focused editable node; verify "
                "the value."
            ),
        )

    def _clear_text_adb(
        self,
        *,
        delete_count: int | None,
        settle_ms: int,
        observation: Observation | None,
        index: int | None,
    ) -> tuple[dict[str, Any], UiNode]:
        node = self._resolve_text_target(observation, index)
        if not node.text_available:
            raise ControlError(
                "TEXT_READBACK_UNAVAILABLE",
                "The active observation backend cannot read field text, so clear/replace "
                "cannot be verified.",
                {"node": node.to_dict()},
                exit_code=5,
            )
        if node.password and delete_count is None:
            raise ControlError(
                "UNREADABLE_PASSWORD",
                "The focused password value is unreadable; pass --delete-count or use an "
                "Accessibility companion.",
                exit_code=5,
            )
        count = delete_count if delete_count is not None else len(node.text)
        if delete_count is None and count > 4_000:
            raise ControlError(
                "INVALID_DELETE_COUNT",
                "delete_count must be between 0 and 4000.",
                {"delete_count": count},
                exit_code=2,
            )
        node = self._focus_text_target(node, index)
        if count == 0:
            verified = not node.password and node.text == ""
            result = {
                "ok": verified,
                "tool": "clear_text",
                "serial": self.serial,
                "already_empty": verified,
                "delivered": False,
                "verified": verified,
            }
            if not verified:
                result["code"] = (
                    "CLEAR_OUTCOME_UNKNOWN" if node.password else "CLEAR_VERIFICATION_FAILED"
                )
                result["message"] = (
                    "A zero delete count cannot prove that a password field is empty."
                    if node.password
                    else "The focused field is not empty and delete_count was zero."
                )
            return result, node
        self.adb.shell(self.serial, ["input", "keyevent", "KEYCODE_MOVE_END"])
        remaining = count
        while remaining > 0:
            batch = min(remaining, 100)
            self.adb.shell(
                self.serial,
                ["input", "keyevent", *(["KEYCODE_DEL"] * batch)],
                timeout_seconds=max(15, batch / 4),
            )
            remaining -= batch
        time.sleep(settle_ms / 1_000)
        after = self.capture.capture(
            self.serial,
            include_screenshot=False,
            max_nodes=500,
            persist=False,
        )
        focused = [item for item in after.nodes if item.focused and item.editable]
        verified = (
            len(focused) == 1
            and _same_text_target(node, focused[0])
            and not focused[0].password
            and focused[0].text == ""
        )
        result = {
            "ok": verified,
            "tool": "clear_text",
            "serial": self.serial,
            "method": "MOVE_END_AND_KEYCODE_DEL",
            "delete_count": count,
            "delivered": True,
            "verified": verified,
            "note": (
                "Password fields cannot be read back."
                if node.password
                else "Focused text was re-observed."
            ),
        }
        if not verified:
            result["code"] = (
                "CLEAR_OUTCOME_UNKNOWN" if node.password else "CLEAR_VERIFICATION_FAILED"
            )
            result["message"] = (
                "Delete key events were delivered, but a password field cannot be read back."
                if node.password
                else (
                    "Delete key events were delivered, but the same focused field was not "
                    "re-observed as empty."
                )
            )
        return result, node

    def _resolve_text_target(
        self,
        observation: Observation | None,
        index: int | None,
    ) -> UiNode:
        if observation is None:
            return self._focused_editable_observation()
        assert index is not None
        _, target = self._validated_live_node(observation, index)
        if not target.editable:
            raise ControlError(
                "NODE_NOT_EDITABLE",
                "The selected observation node is not editable.",
                {"index": index, "node": target.to_dict()},
                exit_code=4,
            )
        return target

    def _focus_text_target(self, target: UiNode, index: int | None) -> UiNode:
        if index is None:
            return target
        bounds = target.action_bounds or target.bounds
        self.adb.shell(
            self.serial,
            ["input", "tap", str(bounds.center_x), str(bounds.center_y)],
        )
        time.sleep(0.25)
        focused = self._focused_editable_observation()
        try:
            match_live_node(target, [focused])
        except ControlError as failure:
            raise ControlError(
                "TEXT_TARGET_NOT_FOCUSED",
                "The selected editable node did not become the unique focused field.",
                {
                    "index": index,
                    "target": target.to_dict(),
                    "focused": focused.to_dict(),
                },
                exit_code=4,
            ) from failure
        return focused

    def _scroll_bounds(self, observation: Observation) -> Rect:
        candidates = {
            (
                rect.left,
                rect.top,
                rect.right,
                rect.bottom,
            ): rect
            for node in observation.nodes
            if (rect := (node.scroll_bounds or (node.bounds if node.scrollable else None)))
            and rect.area > 0
        }
        if candidates:
            return max(candidates.values(), key=lambda rect: rect.area)
        display = observation.display
        return Rect(
            left=int(display.width * 0.08),
            top=int(display.height * 0.12),
            right=int(display.width * 0.92),
            bottom=int(display.height * 0.88),
        )

    def _delivered_result(self, tool: str, **values: Any) -> dict[str, Any]:
        return {
            "ok": True,
            "tool": tool,
            "serial": self.serial,
            "delivered": True,
            "executor": "adb",
            **values,
        }

    def _should_try_companion(self) -> bool:
        if self.backend_policy == "adb":
            return False
        if self.companion is None:
            if self.backend_policy == "companion":
                raise ControlError(
                    "COMPANION_UNAVAILABLE",
                    "Companion backend was required but no host client is configured.",
                    exit_code=5,
                )
            return False
        return True

    def _try_companion_action(
        self,
        operation: str,
        params: dict[str, Any],
        *,
        tool: str,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any] | None:
        if not self._should_try_companion():
            return None
        assert self.companion is not None
        try:
            result = self.companion.call(
                operation,
                params,
                timeout_seconds=timeout_seconds,
            )
        except CompanionUnavailable as failure:
            if self.backend_policy == "auto":
                return None
            raise self._companion_unavailable(failure) from failure
        return self._companion_result(tool, result)

    def _require_companion_action(
        self,
        operation: str,
        params: dict[str, Any],
        *,
        tool: str,
    ) -> dict[str, Any]:
        result = self._try_companion_action(operation, params, tool=tool)
        if result is not None:
            return result
        raise ControlError(
            "COMPANION_REQUIRED",
            f"{tool} requires an installed, paired, and enabled Companion APK.",
            exit_code=5,
        )

    def _required_companion_node_action(
        self,
        operation: str,
        observation: Observation,
        index: int,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if observation.serial != self.serial:
            raise ControlError(
                "OBSERVATION_DEVICE_MISMATCH",
                "Observation belongs to a different Android device.",
                {"observation_serial": observation.serial, "selected_serial": self.serial},
                exit_code=4,
            )
        if self.companion is None or self.backend_policy == "adb":
            raise ControlError(
                "CROSS_BACKEND_NODE",
                "A Companion observation must be executed by the Companion backend.",
                {"backend_policy": self.backend_policy},
                exit_code=4,
            )
        params = companion_node_params(observation, index)
        params.update(extra or {})
        try:
            result = self.companion.call(operation, params)
        except CompanionUnavailable as failure:
            raise self._companion_unavailable(failure) from failure
        return _with_target_context(
            self._companion_result(operation, result),
            observation,
            index,
        )

    def _validate_observation_policy(self, observation: Observation) -> None:
        if self.backend_policy == "companion" and observation.backend != COMPANION_BACKEND:
            raise ControlError(
                "CROSS_BACKEND_NODE",
                "A non-Companion observation cannot be used when the Companion "
                "backend is required.",
                {
                    "backend_policy": self.backend_policy,
                    "observation_backend": observation.backend,
                },
                exit_code=4,
            )

    def _load_observed_target(
        self,
        observation_path: Path,
        index: int | None,
        selector: NodeSelector | None,
    ) -> tuple[Observation, int]:
        observation, target_index = self._load_optional_observed_target(
            observation_path,
            index,
            selector,
        )
        assert observation is not None and target_index is not None
        return observation, target_index

    def _load_optional_observed_target(
        self,
        observation_path: Path | None,
        index: int | None,
        selector: NodeSelector | None,
    ) -> tuple[Observation | None, int | None]:
        if not validate_observed_node_target(observation_path, index, selector):
            return None, None
        assert observation_path is not None
        observation = Observation.load(observation_path)
        self._validate_observation_policy(observation)
        if selector is not None:
            _validate_selector_capabilities(observation, selector)
        target = observation.node(index) if index is not None else select_unique_node(
            observation.nodes,
            selector,
            tree_truncated=observation.truncated,
        )
        return observation, target.index

    def _root_action(
        self,
        operation: str,
        params: dict[str, Any],
        *,
        tool: str,
    ) -> dict[str, Any]:
        if self.root_policy == "disabled":
            raise ControlError(
                "ROOT_DISABLED",
                "Root use is disabled. Pass --root-policy allowed explicitly.",
                exit_code=5,
            )
        if self.companion is None:
            raise ControlError(
                "COMPANION_REQUIRED",
                "Typed Root operations execute inside the Companion APK.",
                exit_code=5,
            )
        try:
            raw_result = self.companion.call(operation, params, timeout_seconds=15)
        except CompanionUnavailable as failure:
            raise self._companion_unavailable(failure) from failure
        result = self._companion_result(tool, raw_result)
        result["root_policy"] = self.root_policy
        return result

    def _companion_result(self, tool: str, result: dict[str, Any]) -> dict[str, Any]:
        return {
            **result,
            "tool": tool,
            "serial": self.serial,
            "executor": "companion",
        }

    @staticmethod
    def _companion_unavailable(failure: CompanionUnavailable) -> ControlError:
        return ControlError(
            "COMPANION_UNAVAILABLE",
            "The Companion endpoint is not reachable through ADB forwarding.",
            {"failure": str(failure)},
            exit_code=5,
        )


def _with_target_context(
    result: dict[str, Any],
    observation: Observation | None,
    index: int | None,
) -> dict[str, Any]:
    if observation is None or index is None:
        return result
    return {
        **result,
        "observation_id": observation.observation_id,
        "index": index,
    }


def match_live_node(target: UiNode, live_nodes: Iterable[UiNode]) -> UiNode:
    nodes = list(live_nodes)
    exact = [node for node in nodes if node.identity_value() == target.identity_value()]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        exact = [node for node in exact if node.bounds.iou(target.bounds) >= 0.5]
        if len(exact) == 1:
            return exact[0]
        raise ControlError(
            "AMBIGUOUS_NODE",
            "The stored node identity matches multiple live nodes.",
            {"target": target.to_dict(), "match_count": len(exact)},
            exit_code=4,
        )

    coarse = [
        node
        for node in nodes
        if node.package_name == target.package_name
        and node.class_name == target.class_name
        and (
            (target.resource_id and node.resource_id == target.resource_id)
            or (not target.resource_id and target.desc and node.desc == target.desc)
            or (
                not target.resource_id
                and not target.desc
                and target.text
                and node.text == target.text
            )
        )
    ]
    if coarse:
        raise ControlError(
            "IDENTITY_CHANGED",
            "A similar live node exists, but its observed identity changed.",
            {
                "target": target.to_dict(),
                "candidates": [node.to_dict() for node in coarse[:10]],
            },
            exit_code=4,
        )
    raise ControlError(
        "STALE_NODE",
        "The observed node no longer exists uniquely in the current UI.",
        {"target": target.to_dict()},
        exit_code=4,
    )


def _same_text_target(before: UiNode, after: UiNode) -> bool:
    return (
        before.package_name == after.package_name
        and before.class_name == after.class_name
        and before.path == after.path
        and before.resource_id == after.resource_id
        and before.desc == after.desc
        and before.bounds == after.bounds
    )


def _validate_selector_capabilities(
    observation: Observation,
    selector: NodeSelector,
) -> None:
    unavailable: list[str] = []
    if selector.text is not None and not observation.text_available:
        unavailable.append("text")
    if selector.desc is not None and not observation.desc_available:
        unavailable.append("desc")
    if unavailable:
        raise ControlError(
            "SELECTOR_FIELD_UNAVAILABLE",
            "The observation backend does not expose requested selector fields.",
            {"backend": observation.backend, "fields": unavailable},
            exit_code=4,
        )


def validate_observed_node_target(
    observation_path: Path | None,
    index: int | None,
    selector: NodeSelector | None,
) -> bool:
    if observation_path is None:
        if index is not None or selector is not None:
            raise ControlError(
                "INCOMPLETE_NODE_TARGET",
                "Node index or selector requires --observation.",
                exit_code=2,
            )
        return False
    if (index is None) == (selector is None):
        raise ControlError(
            "INVALID_NODE_TARGET",
            "Provide exactly one of --index or a node selector with --observation.",
            exit_code=2,
        )
    return True


def validate_screen_point(x: int, y: int, display: DisplayInfo) -> tuple[int, int]:
    if not 0 <= x < display.width or not 0 <= y < display.height:
        raise ControlError(
            "COORDINATE_OUT_OF_RANGE",
            "Screen coordinate is outside the current display.",
            {"x": x, "y": y, "display": display.to_dict()},
            exit_code=2,
        )
    return x, y


def encode_adb_input_text(text: str) -> str:
    if not text:
        raise ControlError("INVALID_TEXT", "Text must not be empty.", exit_code=2)
    if not text.isascii():
        raise ControlError(
            "UNICODE_INPUT_UNAVAILABLE",
            "Pure adb input text is not reliable for Unicode. Add an IME/Accessibility companion.",
            {"chars": len(text)},
            exit_code=5,
        )
    if not SAFE_ADB_TEXT_PATTERN.fullmatch(text):
        raise ControlError(
            "UNSAFE_ADB_TEXT",
            "Text contains characters that cannot be safely delivered through adb input text.",
            {
                "allowed": "ASCII letters, digits, spaces, and .,/ @ _ + - : = ! ?",
                "chars": len(text),
            },
            exit_code=5,
        )
    return text.replace(" ", "%s")


def _validate_text_length(
    text: str,
    maximum: int,
    tool: str,
    *,
    allow_empty: bool,
) -> None:
    if not text and not allow_empty:
        raise ControlError("INVALID_TEXT", f"{tool} requires non-empty text.", exit_code=2)
    if len(text) > maximum:
        raise ControlError(
            "TEXT_TOO_LONG",
            f"{tool} accepts at most {maximum} characters.",
            {"chars": len(text), "maximum": maximum},
            exit_code=2,
        )


def _validate_clear_parameters(delete_count: int | None, settle_ms: int) -> None:
    _bounded(settle_ms, 100, 5_000, "settle_ms")
    if delete_count is not None and not 0 <= delete_count <= 4_000:
        raise ControlError(
            "INVALID_DELETE_COUNT",
            "delete_count must be between 0 and 4000.",
            {"delete_count": delete_count},
            exit_code=2,
        )


def scroll_gesture(bounds: Rect, direction: str) -> tuple[tuple[int, int], tuple[int, int]]:
    normalized = _direction(direction)
    horizontal_padding = max(8, int(bounds.width * 0.2))
    vertical_padding = max(8, int(bounds.height * 0.2))
    center_x, center_y = bounds.center_x, bounds.center_y
    if normalized == "down":
        return (
            (center_x, bounds.bottom - vertical_padding),
            (center_x, bounds.top + vertical_padding),
        )
    if normalized == "up":
        return (
            (center_x, bounds.top + vertical_padding),
            (center_x, bounds.bottom - vertical_padding),
        )
    if normalized == "right":
        return (
            (bounds.right - horizontal_padding, center_y),
            (bounds.left + horizontal_padding, center_y),
        )
    return (
        (bounds.left + horizontal_padding, center_y),
        (bounds.right - horizontal_padding, center_y),
    )


def infer_scroll_movement(
    before: Observation,
    after: Observation,
    bounds: Rect,
    direction: str,
) -> dict[str, Any]:
    if before.foreground.package and after.foreground.package != before.foreground.package:
        return {
            "status": "FOREGROUND_CHANGED",
            "message": "The foreground package changed while verifying the scroll.",
            "before_package": before.foreground.package,
            "after_package": after.foreground.package,
        }
    before_anchors = unique_nodes_by_anchor(
        node for node in before.nodes if bounds.contains(node.center_x, node.center_y)
    )
    after_anchors = unique_nodes_by_anchor(after.nodes)
    deltas: list[int] = []
    vertical = direction in {"up", "down"}
    for key, old in before_anchors.items():
        current = after_anchors.get(key)
        if current is None:
            continue
        delta = (current.center_y - old.center_y) if vertical else (current.center_x - old.center_x)
        if abs(delta) >= 4:
            deltas.append(delta)
    if len(deltas) < 2:
        return {
            "status": "OUTCOME_UNKNOWN",
            "message": "The swipe was delivered, but fewer than two anchors showed movement.",
            "matched_anchor_count": len(set(before_anchors) & set(after_anchors)),
            "moving_anchor_count": len(deltas),
        }

    positive = [delta for delta in deltas if delta > 0]
    negative = [delta for delta in deltas if delta < 0]
    dominant = positive if len(positive) > len(negative) else negative
    if len(positive) == len(negative) or len(dominant) < 2 or len(dominant) * 3 < len(deltas) * 2:
        return {
            "status": "OUTCOME_UNKNOWN",
            "message": "Anchor movement did not have a consistent dominant direction.",
            "moving_anchor_count": len(deltas),
            "positive_count": len(positive),
            "negative_count": len(negative),
        }

    center = float(statistics.median(dominant))
    tolerance = max(4.0, abs(center) * 0.5)
    consistent = [delta for delta in dominant if abs(delta - center) <= tolerance]
    if len(consistent) < 2 or len(consistent) * 3 < len(deltas) * 2:
        return {
            "status": "OUTCOME_UNKNOWN",
            "message": "Anchor movement was too dispersed to prove a scroll.",
            "moving_anchor_count": len(deltas),
            "consistent_anchor_count": len(consistent),
        }

    median_delta = int(statistics.median(consistent))
    expected_sign = -1 if direction in {"down", "right"} else 1
    if median_delta * expected_sign <= 0:
        return {
            "status": "DIRECTION_MISMATCH",
            "message": "Live node anchors moved opposite to the requested content direction.",
            "axis": "y" if vertical else "x",
            "median_content_delta": median_delta,
            "sample_count": len(consistent),
        }
    return {
        "status": "MOVED",
        "message": "Scroll direction was verified from live node anchor movement.",
        "verified_by": "anchor_motion",
        "axis": "y" if vertical else "x",
        "median_content_delta": median_delta,
        "sample_count": len(consistent),
    }


def _validate_foreground(observed: ForegroundInfo, current: ForegroundInfo) -> None:
    if not observed.package or not current.package:
        raise ControlError(
            "FOREGROUND_UNAVAILABLE",
            "Foreground package could not be established for stale-state validation.",
            {"observed": observed.to_dict(), "current": current.to_dict()},
            exit_code=4,
        )
    if observed.package and current.package and observed.package != current.package:
        raise ControlError(
            "STALE_FOREGROUND",
            "Foreground package changed after the observation.",
            {"observed": observed.to_dict(), "current": current.to_dict()},
            exit_code=4,
        )
    if observed.component and current.component and observed.component != current.component:
        raise ControlError(
            "STALE_FOREGROUND",
            "Foreground activity changed after the observation.",
            {"observed": observed.to_dict(), "current": current.to_dict()},
            exit_code=4,
        )


def _direction(value: str) -> str:
    normalized = value.strip().lower()
    if normalized not in SUPPORTED_DIRECTIONS:
        raise ControlError(
            "INVALID_DIRECTION",
            "direction must be up, down, left, or right.",
            {"direction": value},
            exit_code=2,
        )
    return normalized


def _bounded(value: int, minimum: int, maximum: int, name: str) -> int:
    if not minimum <= value <= maximum:
        raise ControlError(
            "INVALID_ARGUMENT",
            f"{name} must be between {minimum} and {maximum}.",
            {name: value},
            exit_code=2,
        )
    return value


def _text_matches(
    value: str,
    needle: str,
    mode: str,
    regex: re.Pattern[str] | None,
) -> bool:
    if mode == "exact":
        return value == needle
    if mode == "prefix":
        return value.startswith(needle)
    if mode == "regex":
        return bool(regex and regex.search(value))
    return needle.lower() in value.lower()
