from __future__ import annotations

import base64
import hashlib
import json
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from adb_control_lib.adb import AdbResult, DisplayInfo, ForegroundInfo  # noqa: E402
from adb_control_lib import cli as cli_module  # noqa: E402
from adb_control_lib.companion import (  # noqa: E402
    CompanionClient,
    CompanionObservationCapture,
    CompanionUnavailable,
)
from adb_control_lib.controller import (  # noqa: E402
    AndroidController,
    infer_scroll_movement,
)
from adb_control_lib.errors import ControlError  # noqa: E402
from adb_control_lib.observation import (  # noqa: E402
    NodeSelector,
    Observation,
    Rect,
    UiNode,
    node_condition_met,
    select_unique_node,
)


def make_node(anchor: str, x: int, y: int, *, text: str = "") -> UiNode:
    return UiNode(
        index=0,
        path="0",
        text=text,
        desc="",
        resource_id=anchor,
        class_name="android.widget.TextView",
        package_name="dev.example",
        bounds=Rect(x, y, x + 10, y + 10),
        clickable=False,
        long_clickable=False,
        scrollable=False,
        focusable=False,
        focused=False,
        editable=False,
        password=False,
        enabled=True,
        checkable=False,
        selected=False,
        checked=False,
    )


def make_editable(text: str) -> UiNode:
    node = make_node("dev.example:id/input", 10, 20, text=text)
    return replace(
        node,
        class_name="android.widget.EditText",
        focusable=True,
        focused=True,
        editable=True,
    )


def make_observation(
    nodes: list[UiNode],
    *,
    component: str = "dev.example/.MainActivity",
    backend: str = "uiautomator",
    display: DisplayInfo | None = None,
) -> Observation:
    return Observation(
        observation_id="observation",
        created_at="2026-08-12T00:00:00+00:00",
        serial="SERIAL",
        foreground=ForegroundInfo(package="dev.example", component=component),
        display=display or DisplayInfo(width=1080, height=2400, density=420, rotation=0),
        xml_sha256="hash",
        nodes=tuple(nodes),
        truncated=False,
        backend=backend,
    )


class ScrollEvidenceTests(unittest.TestCase):
    BOUNDS = Rect(0, 0, 1080, 2400)

    def test_one_moving_anchor_is_not_proof(self) -> None:
        before = make_observation([make_node("a", 20, 100)])
        after = make_observation([make_node("a", 20, 80)])

        result = infer_scroll_movement(before, after, self.BOUNDS, "down")

        self.assertEqual(result["status"], "OUTCOME_UNKNOWN")

    def test_two_consistent_anchors_prove_each_requested_direction(self) -> None:
        cases = {
            "up": ((20, 100, 20, 200), (20, 120, 20, 220)),
            "down": ((20, 100, 20, 200), (20, 80, 20, 180)),
            "left": ((100, 20, 200, 20), (120, 20, 220, 20)),
            "right": ((100, 20, 200, 20), (80, 20, 180, 20)),
        }

        for direction, (old, new) in cases.items():
            with self.subTest(direction=direction):
                before = make_observation(
                    [make_node("a", old[0], old[1]), make_node("b", old[2], old[3])]
                )
                after = make_observation(
                    [make_node("a", new[0], new[1]), make_node("b", new[2], new[3])]
                )

                result = infer_scroll_movement(before, after, self.BOUNDS, direction)

                self.assertEqual(result["status"], "MOVED")
                self.assertEqual(result["sample_count"], 2)

    def test_opposed_or_dispersed_motion_is_not_proof(self) -> None:
        before = make_observation(
            [make_node("a", 20, 100), make_node("b", 20, 200)]
        )
        opposed = make_observation(
            [make_node("a", 20, 80), make_node("b", 20, 220)]
        )
        dispersed = make_observation(
            [make_node("a", 20, 90), make_node("b", 20, 100)]
        )

        self.assertEqual(
            infer_scroll_movement(before, opposed, self.BOUNDS, "down")["status"],
            "OUTCOME_UNKNOWN",
        )
        self.assertEqual(
            infer_scroll_movement(before, dispersed, self.BOUNDS, "down")["status"],
            "OUTCOME_UNKNOWN",
        )


class NodeSelectorTests(unittest.TestCase):
    def test_selector_requires_one_unique_exact_match(self) -> None:
        first = make_node("dev.example:id/first", 10, 20, text="Submit")
        second = replace(
            make_node("dev.example:id/second", 30, 40, text="Submit"),
            index=1,
        )

        matched = select_unique_node(
            [first, second],
            NodeSelector(resource_id="dev.example:id/second", text="Submit"),
            tree_truncated=False,
        )

        self.assertEqual(matched.index, 1)

        with self.assertRaises(ControlError) as ambiguous:
            select_unique_node(
                [first, second],
                NodeSelector(text="Submit"),
                tree_truncated=False,
            )
        self.assertEqual(ambiguous.exception.code, "AMBIGUOUS_NODE")

        with self.assertRaises(ControlError) as missing:
            select_unique_node(
                [first, second],
                NodeSelector(text="Missing"),
                tree_truncated=False,
            )
        self.assertEqual(missing.exception.code, "NODE_NOT_FOUND")

    def test_truncated_tree_cannot_prove_selector_uniqueness(self) -> None:
        node = make_node("dev.example:id/submit", 10, 20)

        with self.assertRaises(ControlError) as failure:
            select_unique_node(
                [node],
                NodeSelector(resource_id="dev.example:id/submit"),
                tree_truncated=True,
            )

        self.assertEqual(failure.exception.code, "UI_TREE_TRUNCATED")

    def test_checked_condition_requires_a_checkable_node(self) -> None:
        regular = make_node("dev.example:id/label", 10, 20)
        checkbox = replace(regular, checkable=True, checked=True)

        with self.assertRaises(ControlError) as unavailable:
            node_condition_met(regular, "unchecked")

        self.assertEqual(unavailable.exception.code, "NODE_STATE_UNAVAILABLE")
        self.assertTrue(node_condition_met(checkbox, "checked"))
        self.assertTrue(node_condition_met(None, "absent"))

    def test_selector_drives_existing_observation_action_without_a_second_load(self) -> None:
        first = make_node("dev.example:id/first", 10, 20)
        second = replace(make_node("dev.example:id/second", 30, 40), index=1)
        stored = make_observation([first, second])
        live = make_observation([second])
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "adb"
        controller.adb = Mock()
        controller._validated_live_node = Mock(return_value=(live, second))

        with patch(
            "adb_control_lib.controller.Observation.load",
            return_value=stored,
        ) as load:
            result = controller.tap_element(
                Path("observation.json"),
                None,
                NodeSelector(resource_id="dev.example:id/second"),
            )

        self.assertTrue(result["ok"])
        self.assertEqual(result["index"], 1)
        load.assert_called_once_with(Path("observation.json"))
        controller._validated_live_node.assert_called_once_with(stored, 1)

    def test_selector_does_not_execute_from_a_truncated_observation(self) -> None:
        node = make_node("dev.example:id/submit", 10, 20)
        stored = replace(make_observation([node]), truncated=True)
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "adb"
        controller.adb = Mock()
        controller._validated_live_node = Mock()

        with (
            patch(
                "adb_control_lib.controller.Observation.load",
                return_value=stored,
            ),
            self.assertRaises(ControlError) as failure,
        ):
            controller.tap_element(
                Path("observation.json"),
                None,
                NodeSelector(resource_id="dev.example:id/submit"),
            )

        self.assertEqual(failure.exception.code, "UI_TREE_TRUNCATED")
        controller._validated_live_node.assert_not_called()
        controller.adb.shell.assert_not_called()

    def test_index_and_selector_are_mutually_exclusive_before_observation_read(self) -> None:
        controller = object.__new__(AndroidController)

        with (
            patch("adb_control_lib.controller.Observation.load") as load,
            self.assertRaises(ControlError) as failure,
        ):
            controller.tap_element(
                Path("observation.json"),
                0,
                NodeSelector(resource_id="dev.example:id/submit"),
            )

        self.assertEqual(failure.exception.code, "INVALID_NODE_TARGET")
        load.assert_not_called()

    def test_wait_node_uses_existing_adb_observation_loop(self) -> None:
        node = replace(
            make_node("dev.example:id/submit", 10, 20),
            enabled=True,
        )
        observation = make_observation([node])
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.capture = Mock()
        controller.capture.capture.return_value = observation
        controller._try_companion_action = Mock(return_value=None)

        result = controller.wait_node(
            NodeSelector(resource_id="dev.example:id/submit"),
            "enabled",
            500,
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["attempts"], 1)
        self.assertEqual(result["matched_node"]["resource_id"], node.resource_id)

    def test_wait_node_does_not_treat_a_truncated_tree_as_absent(self) -> None:
        truncated = replace(make_observation([]), truncated=True)
        complete = make_observation([])
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.capture = Mock()
        controller.capture.capture.side_effect = [truncated, complete]
        controller._try_companion_action = Mock(return_value=None)

        with (
            patch("adb_control_lib.controller.time.monotonic", side_effect=[0.0, 0.1]),
            patch("adb_control_lib.controller.time.sleep", return_value=None),
        ):
            result = controller.wait_node(
                NodeSelector(resource_id="dev.example:id/missing"),
                "absent",
                500,
            )

        self.assertTrue(result["ok"])
        self.assertEqual(result["attempts"], 2)

    def test_wait_node_requires_complete_tree_for_a_positive_match(self) -> None:
        node = make_node("dev.example:id/submit", 10, 20)
        truncated = replace(make_observation([node]), truncated=True)
        complete = make_observation([node])
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.capture = Mock()
        controller.capture.capture.side_effect = [truncated, complete]
        controller._try_companion_action = Mock(return_value=None)

        with (
            patch("adb_control_lib.controller.time.monotonic", side_effect=[0.0, 0.1]),
            patch("adb_control_lib.controller.time.sleep", return_value=None),
        ):
            result = controller.wait_node(
                NodeSelector(resource_id="dev.example:id/submit"),
                "present",
                500,
            )

        self.assertTrue(result["ok"])
        self.assertEqual(result["attempts"], 2)

    def test_wait_node_reports_truncation_when_absence_cannot_be_proven(self) -> None:
        observation = replace(make_observation([]), truncated=True)
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.capture = Mock()
        controller.capture.capture.return_value = observation
        controller._try_companion_action = Mock(return_value=None)

        with patch(
            "adb_control_lib.controller.time.monotonic",
            side_effect=[0.0, 0.5],
        ):
            result = controller.wait_node(
                NodeSelector(resource_id="dev.example:id/missing"),
                "absent",
                500,
            )

        self.assertFalse(result["ok"])
        self.assertEqual(result["code"], "TIMEOUT")
        self.assertTrue(result["ui_tree_truncated"])

    def test_wait_node_routes_exact_selector_to_companion(self) -> None:
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller._try_companion_action = Mock(
            return_value={"ok": True, "tool": "wait_node"}
        )
        selector = NodeSelector(text="Ready")

        result = controller.wait_node(selector, "present", 1_000)

        self.assertTrue(result["ok"])
        controller._try_companion_action.assert_called_once_with(
            "wait_node",
            {
                "selector": {"text": "Ready"},
                "until": "present",
                "timeout_ms": 1_000,
            },
            tool="wait_node",
            timeout_seconds=4.0,
        )

class TextWorkflowTests(unittest.TestCase):
    def test_adb_replace_delivers_without_rechecking_the_text_target(self) -> None:
        target = make_editable("old value")
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller._try_companion_action = Mock(return_value=None)
        controller._clear_text_adb = Mock(return_value=({"ok": True}, target))
        controller._deliver_adb_text = Mock(return_value={"ok": True})
        controller._focused_editable_observation = Mock(return_value=make_editable("new value"))
        controller.clear_text = Mock(side_effect=AssertionError("public backend router re-entered"))
        controller.input_text = Mock(side_effect=AssertionError("public backend router re-entered"))
        controller._input_text_adb = Mock(
            side_effect=AssertionError("text target was checked again after verified clear")
        )

        with patch("adb_control_lib.controller.time.sleep", return_value=None):
            result = AndroidController.replace_text(
                controller,
                "new value",
                delete_count=None,
                settle_ms=100,
            )

        self.assertTrue(result["ok"])
        controller._try_companion_action.assert_called_once()
        controller._clear_text_adb.assert_called_once()
        controller._deliver_adb_text.assert_called_once_with("new value", "new%svalue")
        controller._input_text_adb.assert_not_called()

    def test_empty_adb_replace_reuses_the_verified_clear_result(self) -> None:
        target = make_editable("")
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller._try_companion_action = Mock(return_value=None)
        controller._clear_text_adb = Mock(
            return_value=({"ok": True, "verified": True}, target)
        )
        controller._deliver_adb_text = Mock()
        controller._focused_editable_observation = Mock(
            side_effect=AssertionError("empty replacement observed the cleared field twice")
        )

        result = AndroidController.replace_text(
            controller,
            "",
            delete_count=None,
            settle_ms=100,
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["method"], "CLEAR_ONLY")
        self.assertEqual(result["observed_text"], "")
        controller._deliver_adb_text.assert_not_called()
        controller._focused_editable_observation.assert_not_called()

    def test_adb_replace_aborts_when_clear_focus_moves_to_another_field(self) -> None:
        target = make_editable("old")
        other = replace(
            make_editable(""),
            path="1",
            resource_id="dev.example:id/other",
            bounds=Rect(10, 60, 20, 70),
        )
        observation = make_observation([target])
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "adb"
        controller.adb = Mock()
        controller.capture = Mock()
        controller.capture.capture.return_value = make_observation([other])
        controller._resolve_text_target = Mock(return_value=target)
        controller._focus_text_target = Mock(return_value=target)
        controller._deliver_adb_text = Mock()

        with (
            patch("adb_control_lib.controller.Observation.load", return_value=observation),
            patch("adb_control_lib.controller.time.sleep", return_value=None),
        ):
            result = controller.replace_text(
                "new",
                delete_count=None,
                settle_ms=100,
                observation_path=Path("observation.json"),
                index=0,
            )

        self.assertFalse(result["ok"])
        self.assertEqual(result["code"], "REPLACE_ABORTED")
        self.assertEqual(result["clear"]["code"], "CLEAR_VERIFICATION_FAILED")
        controller._deliver_adb_text.assert_not_called()

    def test_adb_replace_verifies_the_same_field_after_text_changes(self) -> None:
        target = make_editable("old")
        cleared = make_editable("")
        replaced = make_editable("new")
        observation = make_observation([target])
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "adb"
        controller.adb = Mock()
        controller.capture = Mock()
        controller.capture.capture.return_value = make_observation([cleared])
        controller._resolve_text_target = Mock(return_value=target)
        controller._focus_text_target = Mock(return_value=target)
        controller._deliver_adb_text = Mock(return_value={"ok": True})
        controller._focused_editable_observation = Mock(return_value=replaced)

        with (
            patch("adb_control_lib.controller.Observation.load", return_value=observation),
            patch("adb_control_lib.controller.time.sleep", return_value=None),
        ):
            result = controller.replace_text(
                "new",
                delete_count=None,
                settle_ms=100,
                observation_path=Path("observation.json"),
                index=0,
            )

        self.assertTrue(result["ok"])
        self.assertTrue(result["verified"])
        controller._deliver_adb_text.assert_called_once_with("new", "new")

    def test_invalid_clear_parameters_fail_before_targeting_or_text_actions(self) -> None:
        observation = make_observation([make_editable("old")])
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "adb"
        controller.adb = Mock()
        controller.capture = Mock()
        controller._resolve_text_target = Mock()
        controller._focus_text_target = Mock()
        controller._deliver_adb_text = Mock()
        actions = {
            "clear_delete_count": lambda: controller.clear_text(
                delete_count=-1,
                observation_path=Path("observation.json"),
                index=0,
            ),
            "clear_settle": lambda: controller.clear_text(
                delete_count=3,
                settle_ms=99,
                observation_path=Path("observation.json"),
                index=0,
            ),
            "replace_delete_count": lambda: controller.replace_text(
                "new",
                delete_count=-1,
                settle_ms=100,
                observation_path=Path("observation.json"),
                index=0,
            ),
            "replace_settle": lambda: controller.replace_text(
                "new",
                delete_count=3,
                settle_ms=99,
                observation_path=Path("observation.json"),
                index=0,
            ),
        }

        with patch(
            "adb_control_lib.controller.Observation.load",
            return_value=observation,
        ):
            for name, action in actions.items():
                with self.subTest(action=name), self.assertRaises(ControlError):
                    action()

        controller.adb.shell.assert_not_called()
        controller.capture.capture.assert_not_called()
        controller._resolve_text_target.assert_not_called()
        controller._focus_text_target.assert_not_called()
        controller._deliver_adb_text.assert_not_called()

    def test_invalid_clear_parameters_fail_before_companion_routing(self) -> None:
        companion = Mock()
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "auto"
        controller.companion = companion
        actions = (
            lambda: controller.clear_text(delete_count=-1),
            lambda: controller.clear_text(settle_ms=99),
            lambda: controller.clear_text(
                delete_count=-1,
                observation_path=Path("observation.json"),
                index=0,
            ),
            lambda: controller.replace_text(
                "new", delete_count=-1, settle_ms=100
            ),
            lambda: controller.replace_text(
                "new", delete_count=None, settle_ms=99
            ),
            lambda: controller.replace_text(
                "new",
                delete_count=None,
                settle_ms=99,
                observation_path=Path("observation.json"),
                index=0,
            ),
        )

        with patch("adb_control_lib.controller.Observation.load") as load:
            for action in actions:
                with self.assertRaises(ControlError):
                    action()

        companion.call.assert_not_called()
        load.assert_not_called()

    def test_text_semantic_failures_do_not_focus_or_mutate_target(self) -> None:
        targets = {
            "password": replace(make_editable("••••"), password=True),
            "textless": replace(make_editable(""), text_available=False),
            "too_long": make_editable("x" * 4_001),
        }
        expected_codes = {
            "password": "UNREADABLE_PASSWORD",
            "textless": "TEXT_READBACK_UNAVAILABLE",
            "too_long": "INVALID_DELETE_COUNT",
        }

        for name, target in targets.items():
            for operation in ("clear", "replace"):
                with self.subTest(target=name, operation=operation):
                    observation = make_observation([target])
                    controller = object.__new__(AndroidController)
                    controller.serial = "SERIAL"
                    controller.backend_policy = "adb"
                    controller.adb = Mock()
                    controller.capture = Mock()
                    controller._validated_live_node = Mock(
                        return_value=(observation, target)
                    )
                    controller._focus_text_target = Mock()
                    controller._deliver_adb_text = Mock()
                    with patch(
                        "adb_control_lib.controller.Observation.load",
                        return_value=observation,
                    ):
                        with self.assertRaises(ControlError) as failure:
                            if operation == "clear":
                                controller.clear_text(
                                    observation_path=Path("observation.json"), index=0
                                )
                            else:
                                controller.replace_text(
                                    "new",
                                    delete_count=None,
                                    settle_ms=100,
                                    observation_path=Path("observation.json"),
                                    index=0,
                                )

                    self.assertEqual(failure.exception.code, expected_codes[name])
                    controller.adb.shell.assert_not_called()
                    controller._focus_text_target.assert_not_called()
                    controller._deliver_adb_text.assert_not_called()

    def test_invalid_local_action_inputs_fail_before_device_access(self) -> None:
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.adb = Mock()
        controller._validate_observation_context = Mock()
        screenshot = replace(
            make_observation([]),
            screenshot_width=100,
            screenshot_height=200,
        )

        with self.assertRaises(ControlError):
            controller.launch_app(package=None, activity="", uri=None)
        with self.assertRaises(ControlError):
            controller.swipe(
                x1=10,
                y1=20,
                x2=10,
                y2=20,
                duration_ms=300,
                coordinate_space="screen",
                observation_path=None,
            )
        with self.assertRaises(ControlError):
            controller.tap(
                x=-1,
                y=20,
                coordinate_space="screen",
                observation_path=None,
            )
        with patch(
            "adb_control_lib.controller.Observation.load",
            return_value=screenshot,
        ):
            with self.assertRaises(ControlError):
                controller.tap(
                    x=100,
                    y=20,
                    coordinate_space="screenshot",
                    observation_path=Path("observation.json"),
                )

        controller.adb.shell.assert_not_called()
        controller.adb.display_info.assert_not_called()
        controller.adb.foreground_info.assert_not_called()
        controller._validate_observation_context.assert_not_called()

    def test_existing_observe_output_fails_before_backend_access(self) -> None:
        controller = object.__new__(AndroidController)
        controller.backend_policy = "auto"
        controller.companion_capture = Mock()
        controller.capture = Mock()

        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ControlError) as failure:
                controller.observe(
                    include_screenshot=False,
                    max_nodes=120,
                    output_directory=Path(directory),
                )

        self.assertEqual(failure.exception.code, "ARTIFACT_DIRECTORY_EXISTS")
        controller.companion_capture.capture.assert_not_called()
        controller.capture.capture.assert_not_called()

    def test_wait_text_exact_preserves_leading_and_trailing_spaces(self) -> None:
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "adb"
        controller.companion = None
        controller.capture = Mock()
        controller.capture.capture.return_value = make_observation(
            [make_node("a", 20, 100, text=" Success ")]
        )

        result = AndroidController.wait_text(
            controller,
            " Success ",
            timeout_ms=500,
            match_mode="exact",
            include_desc=False,
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["matched_node"]["text"], " Success ")


class CompanionObservationTests(unittest.TestCase):
    def test_raw_snapshot_does_not_duplicate_screenshot_payload(self) -> None:
        png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + (1).to_bytes(4, "big") * 2
        client = Mock()
        client.call.return_value = {
            "ok": True,
            "snapshot_id": "snapshot",
            "service_session_id": "session",
            "content_generation": 1,
            "expires_at": "2026-08-12T00:00:45Z",
            "ui_tree_truncated": False,
            "nodes": [],
            "screenshot": {
                "attached": True,
                "png_base64": base64.b64encode(png).decode("ascii"),
            },
        }
        adb = Mock()
        adb.foreground_info.return_value = ForegroundInfo(
            package="dev.example", component="dev.example/.MainActivity"
        )
        adb.display_info.return_value = DisplayInfo(
            width=1080, height=2400, density=420, rotation=0
        )

        with tempfile.TemporaryDirectory() as directory:
            capture = CompanionObservationCapture(adb, client, Path(directory))
            observation = capture.capture(
                "SERIAL",
                include_screenshot=True,
                max_nodes=120,
                output_directory=Path(directory) / "capture",
            )
            raw = json.loads(Path(observation.raw_hierarchy_path).read_text())
            raw_sha256 = hashlib.sha256(
                Path(observation.raw_hierarchy_path).read_bytes()
            ).hexdigest()

        self.assertNotIn("png_base64", raw["screenshot"])
        self.assertEqual(observation.xml_sha256, raw_sha256)
        self.assertTrue(observation.screenshot_path)
        self.assertEqual(observation.screenshot_width, 1)
        self.assertEqual(observation.screenshot_height, 1)

    def test_requested_companion_screenshot_must_be_attached(self) -> None:
        client = Mock()
        client.call.return_value = {
            "ok": True,
            "snapshot_id": "snapshot",
            "service_session_id": "session",
            "content_generation": 1,
            "expires_at": "2026-08-12T00:00:45Z",
            "ui_tree_truncated": False,
            "nodes": [],
            "screenshot": {
                "attached": False,
                "code": "SCREENSHOT_FAILED",
                "android_error": 2,
            },
        }

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "capture"
            capture = CompanionObservationCapture(Mock(), client, Path(directory))
            with self.assertRaises(ControlError) as failure:
                capture.capture(
                    "SERIAL",
                    include_screenshot=True,
                    max_nodes=120,
                    output_directory=output,
                )

            self.assertFalse(output.exists())

        self.assertEqual(failure.exception.code, "SCREENSHOT_FAILED")
        self.assertEqual(failure.exception.details["android_error"], 2)


class BackendRoutingTests(unittest.TestCase):
    def test_observe_defaults_to_complete_supported_tree_limit(self) -> None:
        args = cli_module.build_parser().parse_args(
            ["--serial", "SERIAL", "observe"]
        )

        self.assertEqual(args.max_nodes, 500)

    def test_action_is_sent_without_hello_preflight(self) -> None:
        companion = Mock()
        companion.call.return_value = {"ok": True, "delivered": True}
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "auto"
        controller.companion = companion

        result = controller._try_companion_action("tap", {"x": 1, "y": 2}, tool="tap")

        self.assertTrue(result["ok"])
        companion.call.assert_called_once_with(
            "tap",
            {"x": 1, "y": 2},
            timeout_seconds=None,
        )

    def test_auto_uses_adb_only_when_action_was_not_sent(self) -> None:
        companion = Mock()
        companion.call.side_effect = CompanionUnavailable("not connected")
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "auto"
        controller.companion = companion

        result = controller._try_companion_action("tap", {"x": 1, "y": 2}, tool="tap")

        self.assertIsNone(result)
        companion.call.assert_called_once()

    def test_auto_does_not_fallback_after_protocol_mismatch_response(self) -> None:
        companion = Mock()
        companion.call.side_effect = ControlError(
            "COMPANION_PROTOCOL_MISMATCH",
            "Protocol mismatch.",
            {"host": 2, "companion": 1},
            exit_code=3,
        )
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "auto"
        controller.companion = companion

        with self.assertRaises(ControlError) as failure:
            controller._try_companion_action("tap", {"x": 1, "y": 2}, tool="tap")

        self.assertEqual(failure.exception.code, "COMPANION_PROTOCOL_MISMATCH")

    def test_send_failure_after_transport_acceptance_has_unknown_outcome(self) -> None:
        adb = Mock()
        adb.run.return_value = SimpleNamespace(text="42001")
        token_store = Mock()
        token_store.token.return_value = "x" * 32
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.sendall.side_effect = BrokenPipeError("write failed")
        client = CompanionClient(adb, "SERIAL", token_store=token_store)

        with patch(
            "adb_control_lib.companion.socket.create_connection",
            return_value=connection,
        ):
            with self.assertRaises(ControlError) as failure:
                client.call("tap", {"x": 1, "y": 2})

        self.assertEqual(failure.exception.code, "ACTION_OUTCOME_UNKNOWN")

    def test_root_action_does_not_pair_implicitly(self) -> None:
        companion = Mock()
        companion.call.return_value = {"ok": True, "available": True}
        companion.pair.side_effect = AssertionError("implicit pairing")
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.root_policy = "allowed"
        controller.companion = companion

        result = controller._root_action(
            "root_status",
            {},
            tool="root_status",
        )

        self.assertTrue(result["ok"])
        companion.pair.assert_not_called()
        companion.call.assert_called_once_with(
            "root_status",
            {},
            timeout_seconds=15,
        )

    def test_signer_migration_failure_requires_an_explicit_uninstall(self) -> None:
        adb = Mock()
        adb.run.return_value = SimpleNamespace(
            returncode=1,
            text="Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE]",
            error_text="",
        )
        client = CompanionClient(adb, "SERIAL")

        with tempfile.TemporaryDirectory() as directory:
            apk = Path(directory) / "companion.apk"
            apk.write_bytes(b"apk")
            with self.assertRaises(ControlError) as failure:
                client.install(apk)

        self.assertEqual(failure.exception.code, "COMPANION_INSTALL_FAILED")
        self.assertIn("explicit uninstall", failure.exception.message)

    def test_install_companion_does_not_hide_activity_start_failure(self) -> None:
        adb = Mock()
        adb.run.return_value = AdbResult(0, b"Success\n", b"")
        adb.shell.return_value = AdbResult(
            0,
            b"Error: Activity class does not exist.\n",
            b"",
        )
        client = CompanionClient(adb, "SERIAL")
        client.pair = Mock(return_value={"method": "ADB_SHELL_CONTENT_PROVIDER"})

        with tempfile.TemporaryDirectory() as directory:
            apk = Path(directory) / "companion.apk"
            apk.write_bytes(b"apk")
            with self.assertRaises(ControlError) as failure:
                client.install(apk)

        self.assertEqual(failure.exception.code, "COMPANION_ACTIVITY_OPEN_FAILED")
        self.assertEqual(
            failure.exception.details["pairing"],
            {"method": "ADB_SHELL_CONTENT_PROVIDER"},
        )
        adb.shell.assert_called_once_with(
            "SERIAL",
            ["am", "start", "-W", "-n", "dev.jaxson.adbcontrol.companion/.MainActivity"],
            timeout_seconds=20,
            check=False,
        )

    def test_open_settings_requires_android_success_output(self) -> None:
        adb = Mock()
        adb.shell.return_value = AdbResult(
            0,
            b"Error: Activity not started, unable to resolve Intent.\n",
            b"",
        )
        client = CompanionClient(adb, "SERIAL")

        with self.assertRaises(ControlError) as failure:
            client.open_settings()

        self.assertEqual(failure.exception.code, "ACCESSIBILITY_SETTINGS_OPEN_FAILED")

    def test_companion_status_distinguishes_reachability_from_authentication(self) -> None:
        client = CompanionClient(Mock(), "SERIAL")
        client._package_installed = Mock(return_value=True)
        client._accessibility_enabled = Mock(return_value=True)
        client.call = Mock(
            return_value={
                "ok": False,
                "code": "PAIRING_REQUIRED",
                "message": "Pair this host.",
            }
        )

        status = client.status()

        self.assertTrue(status.reachable)
        self.assertTrue(status.compatible)
        self.assertEqual(status.hello["code"], "PAIRING_REQUIRED")

    def test_companion_status_reports_protocol_mismatch_without_hiding_reachability(self) -> None:
        client = CompanionClient(Mock(), "SERIAL")
        client._package_installed = Mock(return_value=True)
        client._accessibility_enabled = Mock(return_value=True)
        client.call = Mock(
            side_effect=ControlError(
                "COMPANION_PROTOCOL_MISMATCH",
                "Protocol mismatch.",
                {"host": 2, "companion": 1},
                exit_code=3,
            )
        )

        status = client.status()

        self.assertTrue(status.reachable)
        self.assertFalse(status.compatible)
        self.assertEqual(
            status.protocol_error["code"],
            "COMPANION_PROTOCOL_MISMATCH",
        )

    def test_launch_app_requires_android_success_output(self) -> None:
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.adb = Mock()
        controller.adb.shell.side_effect = [
            AdbResult(
                returncode=0,
                stdout=b"Error: Activity class dev.missing/.MainActivity does not exist.\n",
                stderr=b"",
            ),
            AdbResult(
                returncode=0,
                stdout=b"** No activities found to run, monkey aborted.\n",
                stderr=b"",
            ),
        ]

        activity = AndroidController.launch_app(
            controller,
            package=None,
            activity="dev.missing/.MainActivity",
            uri=None,
        )
        package = AndroidController.launch_app(
            controller,
            package="dev.missing",
            activity=None,
            uri=None,
        )

        self.assertFalse(activity["ok"])
        self.assertFalse(package["ok"])
        self.assertEqual(activity["code"], "LAUNCH_FAILED")
        self.assertEqual(package["code"], "LAUNCH_FAILED")

    def test_launch_app_accepts_android_success_output(self) -> None:
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.adb = Mock()
        controller.adb.shell.side_effect = [
            AdbResult(
                returncode=0,
                stdout=b"Starting: Intent { cmp=dev.example/.MainActivity }\nStatus: ok\n",
                stderr=b"",
            ),
            AdbResult(
                returncode=0,
                stdout=b"Events injected: 1\n:Monkey finished\n",
                stderr=b"",
            ),
        ]

        activity = AndroidController.launch_app(
            controller,
            package=None,
            activity="dev.example/.MainActivity",
            uri=None,
        )
        package = AndroidController.launch_app(
            controller,
            package="dev.example",
            activity=None,
            uri=None,
        )

        self.assertTrue(activity["ok"])
        self.assertTrue(package["ok"])

    def test_launch_app_reports_the_normalized_package_it_executes(self) -> None:
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.adb = Mock()
        controller.adb.shell.return_value = AdbResult(
            returncode=0,
            stdout=b"Events injected: 1\n:Monkey finished\n",
            stderr=b"",
        )

        result = controller.launch_app(
            package="  dev.example  ",
            activity=None,
            uri=None,
        )

        self.assertEqual(result["target"], "dev.example")
        controller.adb.shell.assert_called_once_with(
            "SERIAL",
            [
                "monkey",
                "-p",
                "dev.example",
                "-c",
                "android.intent.category.LAUNCHER",
                "1",
            ],
            timeout_seconds=30,
        )

    def test_invalid_timeout_fails_before_adb_client_creation(self) -> None:
        for value in ("0", "-1", "nan", "inf"):
            with (
                self.subTest(value=value),
                patch("adb_control_lib.cli.AdbClient") as adb_client,
                patch("adb_control_lib.cli._print_json"),
            ):
                exit_code = cli_module.main(
                    ["--timeout-seconds", value, "devices"]
                )

            self.assertEqual(exit_code, 2)
            adb_client.assert_not_called()

    def test_invalid_node_target_fails_before_adb_client_creation(self) -> None:
        cases = (
            ["wait-node"],
            ["tap-element", "--observation", "observation.json"],
            [
                "input-text",
                "--text",
                "value",
                "--node-resource-id",
                "dev.example:id/input",
            ],
            [
                "tap-element",
                "--observation",
                "observation.json",
                "--index",
                "0",
                "--node-resource-id",
                "dev.example:id/submit",
            ],
        )
        for argv in cases:
            with (
                self.subTest(argv=argv),
                patch("adb_control_lib.cli.AdbClient") as adb_client,
                patch("adb_control_lib.cli._print_json"),
            ):
                exit_code = cli_module.main(argv)

            self.assertEqual(exit_code, 2)
            adb_client.assert_not_called()


class ObservationValidationTests(unittest.TestCase):
    def test_companion_node_action_rejects_a_foreign_device_observation(self) -> None:
        observation = replace(
            make_observation([make_editable("value")], backend="companion_accessibility"),
            serial="OTHER_SERIAL",
            service_session_id="session",
            content_generation=1,
        )
        companion = Mock()
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "auto"
        controller.companion = companion

        with patch(
            "adb_control_lib.controller.Observation.load",
            return_value=observation,
        ):
            with self.assertRaises(ControlError) as failure:
                controller.tap_element(Path("observation.json"), 0)

        self.assertEqual(failure.exception.code, "OBSERVATION_DEVICE_MISMATCH")
        self.assertEqual(failure.exception.exit_code, 4)
        companion.call.assert_not_called()

    def test_companion_policy_rejects_adb_observation_for_targeted_actions(
        self,
    ) -> None:
        observation = make_observation([make_editable("value")])
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "companion"
        controller.adb = Mock()
        controller.capture = Mock()
        controller._validated_live_node = Mock()
        controller._input_text_adb = Mock()
        controller._clear_text_adb = Mock()
        actions = {
            "tap_element": lambda: controller.tap_element(Path("observation.json"), 0),
            "long_press_element": lambda: controller.long_press_element(
                Path("observation.json"), 0
            ),
            "scroll": lambda: controller.scroll(
                "down", 300, 100, Path("observation.json"), 0
            ),
            "input_text": lambda: controller.input_text(
                "x", Path("observation.json"), 0
            ),
            "clear_text": lambda: controller.clear_text(
                observation_path=Path("observation.json"), index=0
            ),
            "replace_text": lambda: controller.replace_text(
                "x",
                delete_count=None,
                settle_ms=100,
                observation_path=Path("observation.json"),
                index=0,
            ),
        }

        with patch(
            "adb_control_lib.controller.Observation.load",
            return_value=observation,
        ):
            for name, action in actions.items():
                with self.subTest(action=name), self.assertRaises(ControlError) as failure:
                    action()
                self.assertEqual(failure.exception.code, "CROSS_BACKEND_NODE")

        controller.adb.shell.assert_not_called()
        controller.capture.capture.assert_not_called()
        controller._validated_live_node.assert_not_called()
        controller._input_text_adb.assert_not_called()
        controller._clear_text_adb.assert_not_called()

    def test_node_action_reads_the_stored_observation_once(self) -> None:
        node = make_node("a", 20, 100)
        stored = make_observation([node])
        live = make_observation([node])
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "adb"
        controller.adb = Mock()
        controller._validated_live_node = Mock(return_value=(live, node))

        with patch(
            "adb_control_lib.controller.Observation.load",
            return_value=stored,
        ) as load:
            result = AndroidController.tap_element(
                controller,
                Path("observation.json"),
                0,
            )

        self.assertTrue(result["ok"])
        load.assert_called_once_with(Path("observation.json"))
        controller._validated_live_node.assert_called_once_with(stored, 0)

    def test_multi_point_gesture_reads_display_once(self) -> None:
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.adb = Mock()
        controller.adb.display_info.return_value = DisplayInfo(
            width=1080,
            height=2400,
            density=420,
            rotation=0,
        )
        controller._try_companion_action = Mock(return_value=None)

        result = AndroidController.swipe(
            controller,
            x1=100,
            y1=200,
            x2=300,
            y2=400,
            duration_ms=500,
            coordinate_space="screen",
            observation_path=None,
        )

        self.assertTrue(result["ok"])
        controller.adb.display_info.assert_called_once_with("SERIAL")

    def test_live_capture_is_the_only_device_state_probe(self) -> None:
        node = make_node("a", 20, 100)
        stored = make_observation([node])
        live = make_observation([node])
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.capture = Mock()
        controller.capture.capture.return_value = live
        controller._validate_same_window = Mock()
        controller._validate_observation_context = Mock(
            side_effect=AssertionError("duplicate device state probe")
        )

        result = controller._validated_live_node(stored, 0)

        self.assertEqual(result, (live, node))
        controller._validate_observation_context.assert_not_called()
        controller._validate_same_window.assert_called_once_with(stored, live)

    def test_truncated_live_capture_does_not_execute_node_action(self) -> None:
        node = make_node("dev.example:id/submit", 10, 20)
        stored = make_observation([node])
        live = replace(make_observation([node]), truncated=True)
        controller = object.__new__(AndroidController)
        controller.serial = "SERIAL"
        controller.backend_policy = "adb"
        controller.adb = Mock()
        controller.capture = Mock()
        controller.capture.capture.return_value = live

        with (
            patch(
                "adb_control_lib.controller.Observation.load",
                return_value=stored,
            ),
            self.assertRaises(ControlError) as failure,
        ):
            controller.tap_element(Path("observation.json"), 0)

        self.assertEqual(failure.exception.code, "UI_TREE_TRUNCATED")
        controller.capture.capture.assert_called_once_with(
            "SERIAL",
            include_screenshot=False,
            max_nodes=500,
            persist=False,
        )
        controller.adb.shell.assert_not_called()

    def test_required_root_policy_is_rejected(self) -> None:
        with self.assertRaises(ControlError) as failure:
            AndroidController(
                Mock(),
                "SERIAL",
                Path("artifacts"),
                backend_policy="adb",
                root_policy="required",
            )

        self.assertEqual(failure.exception.code, "INVALID_ROOT_POLICY")


if __name__ == "__main__":
    unittest.main()
