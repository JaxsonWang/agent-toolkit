"""UIAutomator observation capture, persistence, and node identity helpers."""

from __future__ import annotations

import hashlib
import json
import re
import struct
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .adb import AdbClient, DisplayInfo, ForegroundInfo
from .errors import ControlError
from .window_views import WindowViewDump, parse_window_view_dump


OBSERVATION_VERSION = 2
BOUNDS_PATTERN = re.compile(r"^\[(-?\d+),(-?\d+)]\[(-?\d+),(-?\d+)]$")
UIAUTOMATOR_FALLBACK_CODES = {
    "UIAUTOMATOR_DUMP_FAILED",
    "UI_DUMP_INVALID",
    "UI_XML_PARSE_FAILED",
}


@dataclass(frozen=True, slots=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)

    @property
    def area(self) -> int:
        return self.width * self.height

    @property
    def center_x(self) -> int:
        return self.left + self.width // 2

    @property
    def center_y(self) -> int:
        return self.top + self.height // 2

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom

    def intersection_area(self, other: "Rect") -> int:
        width = max(0, min(self.right, other.right) - max(self.left, other.left))
        height = max(0, min(self.bottom, other.bottom) - max(self.top, other.top))
        return width * height

    def iou(self, other: "Rect") -> float:
        intersection = self.intersection_area(other)
        union = self.area + other.area - intersection
        return intersection / union if union else 0.0

    def to_dict(self) -> dict[str, int]:
        return {
            "left": self.left,
            "top": self.top,
            "right": self.right,
            "bottom": self.bottom,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Rect":
        return cls(
            left=int(value["left"]),
            top=int(value["top"]),
            right=int(value["right"]),
            bottom=int(value["bottom"]),
        )


@dataclass(frozen=True, slots=True)
class UiNode:
    index: int
    path: str
    text: str
    desc: str
    resource_id: str
    class_name: str
    package_name: str
    bounds: Rect
    clickable: bool
    long_clickable: bool
    scrollable: bool
    focusable: bool
    focused: bool
    editable: bool
    password: bool
    enabled: bool
    checkable: bool
    selected: bool
    checked: bool
    text_available: bool = True
    desc_available: bool = True
    action_bounds: Rect | None = None
    long_action_bounds: Rect | None = None
    scroll_bounds: Rect | None = None

    @property
    def center_x(self) -> int:
        return self.bounds.center_x

    @property
    def center_y(self) -> int:
        return self.bounds.center_y

    @property
    def identity_kind(self) -> str:
        if self.resource_id:
            return "resource_id"
        if self.desc:
            return "content_desc"
        if self.text:
            return "text"
        return "bounds"

    def identity_value(self) -> tuple[str, ...]:
        common = (self.package_name, self.class_name)
        if self.resource_id:
            return ("resource_id", *common, self.resource_id, self.text, self.desc)
        if self.desc:
            return ("content_desc", *common, self.desc, self.text)
        if self.text:
            return ("text", *common, self.text)
        return (
            "bounds",
            *common,
            str(self.bounds.left),
            str(self.bounds.top),
            str(self.bounds.right),
            str(self.bounds.bottom),
        )

    def anchor_key(self) -> tuple[str, ...] | None:
        if self.resource_id:
            return ("resource_id", self.package_name, self.class_name, self.resource_id)
        if self.desc:
            return ("content_desc", self.package_name, self.class_name, self.desc)
        if self.text:
            return ("text", self.package_name, self.class_name, self.text)
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "path": self.path,
            "text": self.text,
            "desc": self.desc,
            "resource_id": self.resource_id,
            "class_name": self.class_name,
            "package_name": self.package_name,
            "bounds": self.bounds.to_dict(),
            "center": {"x": self.center_x, "y": self.center_y},
            "clickable": self.clickable,
            "long_clickable": self.long_clickable,
            "scrollable": self.scrollable,
            "focusable": self.focusable,
            "focused": self.focused,
            "editable": self.editable,
            "password": self.password,
            "enabled": self.enabled,
            "checkable": self.checkable,
            "selected": self.selected,
            "checked": self.checked,
            "text_available": self.text_available,
            "desc_available": self.desc_available,
            "identity_kind": self.identity_kind,
            "action_bounds": self.action_bounds.to_dict() if self.action_bounds else None,
            "long_action_bounds": (
                self.long_action_bounds.to_dict() if self.long_action_bounds else None
            ),
            "scroll_bounds": self.scroll_bounds.to_dict() if self.scroll_bounds else None,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "UiNode":
        return cls(
            index=int(value["index"]),
            path=str(value.get("path", "")),
            text=str(value.get("text", "")),
            desc=str(value.get("desc", "")),
            resource_id=str(value.get("resource_id", "")),
            class_name=str(value.get("class_name", "")),
            package_name=str(value.get("package_name", "")),
            bounds=Rect.from_dict(value["bounds"]),
            clickable=bool(value.get("clickable", False)),
            long_clickable=bool(value.get("long_clickable", False)),
            scrollable=bool(value.get("scrollable", False)),
            focusable=bool(value.get("focusable", False)),
            focused=bool(value.get("focused", False)),
            editable=bool(value.get("editable", False)),
            password=bool(value.get("password", False)),
            enabled=bool(value.get("enabled", True)),
            checkable=bool(value.get("checkable", False)),
            selected=bool(value.get("selected", False)),
            checked=bool(value.get("checked", False)),
            text_available=bool(value.get("text_available", True)),
            desc_available=bool(value.get("desc_available", True)),
            action_bounds=_optional_rect(value.get("action_bounds")),
            long_action_bounds=_optional_rect(value.get("long_action_bounds")),
            scroll_bounds=_optional_rect(value.get("scroll_bounds")),
        )


@dataclass(frozen=True, slots=True)
class NodeSelector:
    resource_id: str | None = None
    text: str | None = None
    desc: str | None = None
    class_name: str | None = None
    package_name: str | None = None

    def __post_init__(self) -> None:
        values = (
            self.resource_id,
            self.text,
            self.desc,
            self.class_name,
            self.package_name,
        )
        if not any(value is not None for value in values):
            raise ControlError(
                "INVALID_SELECTOR",
                "Provide at least one node selector field.",
                exit_code=2,
            )
        if any(value is not None and not value for value in values):
            raise ControlError(
                "INVALID_SELECTOR",
                "Node selector values must not be empty.",
                exit_code=2,
            )

    def matches(self, node: UiNode) -> bool:
        return all(
            expected is None or actual == expected
            for expected, actual in (
                (self.resource_id, node.resource_id),
                (self.text, node.text),
                (self.desc, node.desc),
                (self.class_name, node.class_name),
                (self.package_name, node.package_name),
            )
        )

    def to_dict(self) -> dict[str, str]:
        return {
            key: value
            for key, value in (
                ("resource_id", self.resource_id),
                ("text", self.text),
                ("desc", self.desc),
                ("class_name", self.class_name),
                ("package_name", self.package_name),
            )
            if value is not None
        }


NODE_WAIT_CONDITIONS = {
    "present",
    "absent",
    "enabled",
    "disabled",
    "checked",
    "unchecked",
    "selected",
    "unselected",
    "focused",
    "unfocused",
}


def select_unique_node(
    nodes: Iterable[UiNode],
    selector: NodeSelector,
    *,
    tree_truncated: bool,
) -> UiNode:
    matches = [node for node in nodes if selector.matches(node)]
    if len(matches) > 1:
        raise ControlError(
            "AMBIGUOUS_NODE",
            "The selector matches multiple observed nodes.",
            {
                "selector": selector.to_dict(),
                "match_count": len(matches),
                "candidates": [node.to_dict() for node in matches[:10]],
            },
            exit_code=4,
        )
    if tree_truncated:
        raise ControlError(
            "UI_TREE_TRUNCATED",
            "The observation UI tree is truncated, so selector uniqueness cannot be proven.",
            {"selector": selector.to_dict(), "match_count": len(matches)},
            exit_code=4,
        )
    if not matches:
        raise ControlError(
            "NODE_NOT_FOUND",
            "No observed node matches the selector.",
            {"selector": selector.to_dict()},
            exit_code=4,
        )
    return matches[0]


def node_condition_met(node: UiNode | None, condition: str) -> bool:
    if condition not in NODE_WAIT_CONDITIONS:
        raise ControlError(
            "INVALID_NODE_CONDITION",
            "Unsupported node wait condition.",
            {"condition": condition, "supported": sorted(NODE_WAIT_CONDITIONS)},
            exit_code=2,
        )
    if condition == "absent":
        return node is None
    if node is None:
        return False
    if condition == "present":
        return True
    if condition in {"checked", "unchecked"} and not node.checkable:
        raise ControlError(
            "NODE_STATE_UNAVAILABLE",
            "The matched node is not checkable.",
            {"condition": condition, "node": node.to_dict()},
            exit_code=4,
        )
    states = {
        "enabled": node.enabled,
        "disabled": not node.enabled,
        "checked": node.checked,
        "unchecked": not node.checked,
        "selected": node.selected,
        "unselected": not node.selected,
        "focused": node.focused,
        "unfocused": not node.focused,
    }
    return states[condition]


@dataclass(frozen=True, slots=True)
class Observation:
    observation_id: str
    created_at: str
    serial: str
    foreground: ForegroundInfo
    display: DisplayInfo
    xml_sha256: str
    nodes: tuple[UiNode, ...]
    truncated: bool
    backend: str = "uiautomator"
    text_available: bool = True
    desc_available: bool = True
    screenshot_path: str | None = None
    screenshot_width: int | None = None
    screenshot_height: int | None = None
    xml_path: str | None = None
    observation_path: str | None = None
    raw_hierarchy_path: str | None = None
    service_session_id: str | None = None
    content_generation: int | None = None
    expires_at: str | None = None

    def node(self, index: int) -> UiNode:
        match = next((item for item in self.nodes if item.index == index), None)
        if match is None:
            raise ControlError(
                "INVALID_NODE_INDEX",
                f"Observation {self.observation_id} has no node with index {index}.",
                {"observation_id": self.observation_id, "index": index},
                exit_code=4,
            )
        return match

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": OBSERVATION_VERSION,
            "ok": True,
            "tool": "observe",
            "observation_id": self.observation_id,
            "created_at": self.created_at,
            "serial": self.serial,
            "foreground": self.foreground.to_dict(),
            "display": self.display.to_dict(),
            "xml_sha256": self.xml_sha256,
            "node_count": len(self.nodes),
            "ui_tree_truncated": self.truncated,
            "backend": self.backend,
            "backend_context": {
                "service_session_id": self.service_session_id,
                "content_generation": self.content_generation,
                "expires_at": self.expires_at,
            },
            "semantic_capabilities": {
                "text": self.text_available,
                "content_desc": self.desc_available,
            },
            "nodes": [node.to_dict() for node in self.nodes],
            "artifacts": {
                "observation": self.observation_path,
                "ui_xml": self.xml_path,
                "screenshot": self.screenshot_path,
                "raw_hierarchy": self.raw_hierarchy_path,
            },
            "screenshot": {
                "attached": self.screenshot_path is not None,
                "width": self.screenshot_width,
                "height": self.screenshot_height,
            },
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Observation":
        version = int(value.get("version", 0))
        if version != OBSERVATION_VERSION:
            raise ControlError(
                "UNSUPPORTED_OBSERVATION_VERSION",
                f"Unsupported observation version {version}.",
                {"supported": OBSERVATION_VERSION},
                exit_code=4,
            )
        foreground = value.get("foreground") or {}
        display = value.get("display") or {}
        artifacts = value.get("artifacts") or {}
        screenshot = value.get("screenshot") or {}
        semantic_capabilities = value.get("semantic_capabilities") or {}
        backend_context = value.get("backend_context") or {}
        return cls(
            observation_id=str(value["observation_id"]),
            created_at=str(value["created_at"]),
            serial=str(value["serial"]),
            foreground=ForegroundInfo(
                package=str(foreground.get("package", "")),
                component=str(foreground.get("component", "")),
            ),
            display=DisplayInfo(
                width=int(display["width"]),
                height=int(display["height"]),
                density=int(display["density"]) if display.get("density") is not None else None,
                rotation=int(display.get("rotation", 0)),
            ),
            xml_sha256=str(value["xml_sha256"]),
            nodes=tuple(UiNode.from_dict(node) for node in value.get("nodes", [])),
            truncated=bool(value.get("ui_tree_truncated", False)),
            backend=str(value.get("backend", "uiautomator")),
            text_available=bool(semantic_capabilities.get("text", True)),
            desc_available=bool(semantic_capabilities.get("content_desc", True)),
            screenshot_path=_optional_string(artifacts.get("screenshot")),
            screenshot_width=(
                int(screenshot["width"]) if screenshot.get("width") is not None else None
            ),
            screenshot_height=(
                int(screenshot["height"]) if screenshot.get("height") is not None else None
            ),
            xml_path=_optional_string(artifacts.get("ui_xml")),
            observation_path=_optional_string(artifacts.get("observation")),
            raw_hierarchy_path=_optional_string(artifacts.get("raw_hierarchy")),
            service_session_id=_optional_string(backend_context.get("service_session_id")),
            content_generation=(
                int(backend_context["content_generation"])
                if backend_context.get("content_generation") is not None
                else None
            ),
            expires_at=_optional_string(backend_context.get("expires_at")),
        )

    @classmethod
    def load(cls, path: Path) -> "Observation":
        try:
            value = json.loads(path.expanduser().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as failure:
            raise ControlError(
                "OBSERVATION_READ_FAILED",
                f"Failed to read observation: {failure}",
                {"path": str(path)},
                exit_code=4,
            ) from failure
        result = cls.from_dict(value)
        return result if result.observation_path else _replace_observation_path(result, path)


class ObservationCapture:
    """Captures UIAutomator XML and optional screenshots from one exact device."""

    def __init__(self, adb: AdbClient, artifact_root: Path) -> None:
        self.adb = adb
        self.artifact_root = artifact_root.expanduser()

    def capture(
        self,
        serial: str,
        *,
        include_screenshot: bool,
        max_nodes: int,
        output_directory: Path | None = None,
        persist: bool = True,
    ) -> Observation:
        if not 1 <= max_nodes <= 500:
            raise ControlError(
                "INVALID_MAX_NODES",
                "max_nodes must be between 1 and 500.",
                {"max_nodes": max_nodes},
                exit_code=2,
            )
        display = self.adb.display_info(serial)
        foreground = self.adb.foreground_info(serial)
        backend = "uiautomator"
        text_available = True
        desc_available = True
        raw_hierarchy: bytes | None = None
        if self._ui_automation_active(serial):
            window_dump, raw_hierarchy = self._capture_window_views(
                serial,
                foreground,
                max_nodes,
            )
            nodes, truncated = window_dump_nodes(window_dump)
            xml_text = serialize_window_nodes(nodes, window_dump.entry_name)
            backend = "window_view_dump"
            text_available = False
            desc_available = False
        else:
            try:
                xml_text = self._dump_ui_xml(serial)
                nodes, truncated = parse_ui_xml(xml_text, max_nodes=max_nodes)
            except ControlError as failure:
                if failure.code not in UIAUTOMATOR_FALLBACK_CODES:
                    raise
                window_dump, raw_hierarchy = self._capture_window_views(
                    serial,
                    foreground,
                    max_nodes,
                    uiautomator_failure=failure,
                )
                nodes, truncated = window_dump_nodes(window_dump)
                xml_text = serialize_window_nodes(nodes, window_dump.entry_name)
                backend = "window_view_dump"
                text_available = False
                desc_available = False
        if not truncated:
            foreground = reconcile_observation_foreground(foreground, nodes)
        screenshot_bytes = self._capture_screenshot(serial) if include_screenshot else None
        screenshot_dimensions = (
            read_png_dimensions(screenshot_bytes) if screenshot_bytes is not None else (None, None)
        )
        created_at = datetime.now(timezone.utc).isoformat()
        xml_sha256 = hashlib.sha256(xml_text.encode("utf-8")).hexdigest()
        observation_id = hashlib.sha256(
            "\n".join(
                (
                    serial,
                    foreground.component,
                    backend,
                    f"{display.width}x{display.height}@{display.rotation}",
                    xml_sha256,
                    created_at,
                )
            ).encode("utf-8")
        ).hexdigest()[:16]

        directory: Path | None = None
        xml_path: str | None = None
        screenshot_path: str | None = None
        observation_path: str | None = None
        raw_hierarchy_path: str | None = None
        if persist:
            directory = self._create_output_directory(output_directory, observation_id)
            xml_file = directory / "window.xml"
            xml_file.write_text(xml_text, encoding="utf-8")
            xml_path = str(xml_file.resolve())
            if screenshot_bytes is not None:
                screenshot_file = directory / "screenshot.png"
                screenshot_file.write_bytes(screenshot_bytes)
                screenshot_path = str(screenshot_file.resolve())
            if raw_hierarchy is not None:
                raw_file = directory / "window-views.zip"
                raw_file.write_bytes(raw_hierarchy)
                raw_hierarchy_path = str(raw_file.resolve())
            observation_path = str((directory / "observation.json").resolve())

        observation = Observation(
            observation_id=observation_id,
            created_at=created_at,
            serial=serial,
            foreground=foreground,
            display=display,
            xml_sha256=xml_sha256,
            nodes=tuple(nodes),
            truncated=truncated,
            backend=backend,
            text_available=text_available,
            desc_available=desc_available,
            screenshot_path=screenshot_path,
            screenshot_width=screenshot_dimensions[0],
            screenshot_height=screenshot_dimensions[1],
            xml_path=xml_path,
            observation_path=observation_path,
            raw_hierarchy_path=raw_hierarchy_path,
        )
        if directory is not None:
            target = directory / "observation.json"
            temporary = directory / ".observation.json.tmp"
            temporary.write_text(
                json.dumps(observation.to_dict(), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            temporary.replace(target)
        return observation

    def _dump_ui_xml(self, serial: str) -> str:
        remote = f"/data/local/tmp/adb-control-{uuid.uuid4().hex}.xml"
        try:
            dump_result = self.adb.shell(
                serial,
                ["uiautomator", "dump", "--compressed", remote],
                timeout_seconds=20,
                check=False,
            )
            if dump_result.returncode != 0:
                raise ControlError(
                    "UIAUTOMATOR_DUMP_FAILED",
                    "uiautomator dump failed; the window-view backend may be used if available.",
                    {
                        "returncode": dump_result.returncode,
                        "stdout": dump_result.text.strip()[-2_000:],
                        "stderr": dump_result.error_text.strip()[-2_000:],
                    },
                    exit_code=3,
                )
            result = self.adb.exec_out(
                serial,
                ["cat", remote],
                timeout_seconds=10,
            )
        finally:
            self.adb.shell(serial, ["rm", "-f", remote], check=False)
        xml_text = result.stdout.decode("utf-8", errors="strict").strip()
        start = xml_text.find("<?xml")
        if start < 0:
            start = xml_text.find("<hierarchy")
        if start > 0:
            xml_text = xml_text[start:]
        if "<hierarchy" not in xml_text:
            raise ControlError(
                "UI_DUMP_INVALID",
                "uiautomator did not return an Android hierarchy document.",
                {"output": xml_text[:500]},
                exit_code=3,
            )
        return xml_text

    def _ui_automation_active(self, serial: str) -> bool:
        result = self.adb.shell(
            serial,
            ["dumpsys", "accessibility"],
            timeout_seconds=10,
            check=False,
        )
        return bool(re.search(r"(?m)^Ui Automation\[", result.text))

    def _capture_window_views(
        self,
        serial: str,
        foreground: ForegroundInfo,
        max_nodes: int,
        uiautomator_failure: ControlError | None = None,
    ) -> tuple[WindowViewDump, bytes]:
        result = self.adb.exec_out(
            serial,
            ["cmd", "window", "dump-visible-window-views"],
            timeout_seconds=20,
            check=False,
        )
        if result.returncode != 0:
            details: dict[str, Any] = {
                "returncode": result.returncode,
                "stdout": result.text.strip()[-2_000:],
                "stderr": result.error_text.strip()[-2_000:],
            }
            if uiautomator_failure is not None:
                details["uiautomator"] = uiautomator_failure.to_dict()
            raise ControlError(
                "OBSERVATION_BACKENDS_FAILED",
                "Both Android hierarchy observation backends failed.",
                details,
                exit_code=3,
            )
        try:
            return parse_window_view_dump(result.stdout, foreground, max_nodes), result.stdout
        except ControlError as failure:
            if uiautomator_failure is None:
                raise
            raise ControlError(
                "OBSERVATION_BACKENDS_FAILED",
                "uiautomator failed and the window-view fallback could not produce an observation.",
                {
                    "uiautomator": uiautomator_failure.to_dict(),
                    "window_view_dump": failure.to_dict(),
                },
                exit_code=3,
            ) from failure

    def _capture_screenshot(self, serial: str) -> bytes:
        data = self.adb.exec_out(
            serial,
            ["screencap", "-p"],
            timeout_seconds=15,
        ).stdout
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ControlError(
                "SCREENSHOT_INVALID",
                "screencap did not return a PNG image.",
                {"bytes": len(data)},
                exit_code=3,
            )
        return data

    def _create_output_directory(
        self,
        requested: Path | None,
        observation_id: str,
    ) -> Path:
        if requested is not None:
            directory = requested.expanduser()
        else:
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            directory = self.artifact_root / f"{timestamp}-{observation_id[:8]}"
        if directory.exists():
            raise ControlError(
                "ARTIFACT_DIRECTORY_EXISTS",
                "Observation output directory already exists; choose a new path.",
                {"path": str(directory)},
                exit_code=2,
            )
        directory.mkdir(parents=True, exist_ok=False)
        return directory


def parse_ui_xml(xml_text: str, max_nodes: int) -> tuple[list[UiNode], bool]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as failure:
        raise ControlError(
            "UI_XML_PARSE_FAILED",
            f"Failed to parse UIAutomator XML: {failure}",
            exit_code=3,
        ) from failure

    nodes: list[UiNode] = []
    truncated = False

    def visit(
        element: ET.Element,
        path: tuple[int, ...],
        inherited_click: Rect | None,
        inherited_long_click: Rect | None,
        inherited_scroll: Rect | None,
    ) -> None:
        nonlocal truncated
        if truncated:
            return
        bounds = parse_bounds(element.attrib.get("bounds", ""))
        visible = _bool_attr(element, "visible-to-user", default=True)
        enabled = _bool_attr(element, "enabled", default=True)
        clickable = _bool_attr(element, "clickable")
        long_clickable = _bool_attr(element, "long-clickable")
        scrollable = _bool_attr(element, "scrollable")
        click_target = bounds if clickable and bounds else inherited_click
        long_target = bounds if long_clickable and bounds else inherited_long_click
        scroll_target = bounds if scrollable and bounds else inherited_scroll
        class_name = element.attrib.get("class", "")
        editable = "edittext" in class_name.lower() or _bool_attr(element, "editable")
        text = element.attrib.get("text", "")[:500]
        desc = element.attrib.get("content-desc", "")[:500]
        resource_id = element.attrib.get("resource-id", "")[:500]
        meaningful = bool(
            text
            or desc
            or resource_id
            or clickable
            or long_clickable
            or scrollable
            or editable
            or _bool_attr(element, "focused")
        )
        if visible and bounds and bounds.area > 4 and meaningful:
            if len(nodes) >= max_nodes:
                truncated = True
                return
            nodes.append(
                UiNode(
                    index=len(nodes),
                    path="/".join(str(part) for part in path),
                    text=text,
                    desc=desc,
                    resource_id=resource_id,
                    class_name=class_name,
                    package_name=element.attrib.get("package", ""),
                    bounds=bounds,
                    clickable=clickable,
                    long_clickable=long_clickable,
                    scrollable=scrollable,
                    focusable=_bool_attr(element, "focusable"),
                    focused=_bool_attr(element, "focused"),
                    editable=editable,
                    password=_bool_attr(element, "password"),
                    enabled=enabled,
                    checkable=_bool_attr(element, "checkable"),
                    selected=_bool_attr(element, "selected"),
                    checked=_bool_attr(element, "checked"),
                    action_bounds=click_target,
                    long_action_bounds=long_target or click_target,
                    scroll_bounds=scroll_target,
                )
            )
        for child_index, child in enumerate(list(element)):
            visit(
                child,
                (*path, child_index),
                click_target,
                long_target,
                scroll_target,
            )

    for root_index, child in enumerate(list(root)):
        visit(child, (root_index,), None, None, None)
    return nodes, truncated


def window_dump_nodes(window_dump: WindowViewDump) -> tuple[list[UiNode], bool]:
    nodes = [
        UiNode(
            index=index,
            path=node.path,
            text="",
            desc="",
            resource_id=node.resource_id,
            class_name=node.class_name,
            package_name=node.package_name,
            bounds=Rect(*node.bounds),
            clickable=node.clickable,
            long_clickable=False,
            scrollable=node.scrollable,
            focusable=node.focusable,
            focused=node.focused,
            editable=node.editable,
            password=False,
            enabled=node.enabled,
            checkable=node.checkable,
            selected=node.selected,
            checked=node.checked,
            text_available=False,
            desc_available=False,
            action_bounds=Rect(*node.action_bounds) if node.action_bounds else None,
            long_action_bounds=Rect(*node.action_bounds) if node.action_bounds else None,
            scroll_bounds=Rect(*node.scroll_bounds) if node.scroll_bounds else None,
        )
        for index, node in enumerate(window_dump.nodes)
    ]
    return nodes, window_dump.truncated


def serialize_window_nodes(nodes: Iterable[UiNode], entry_name: str) -> str:
    hierarchy = ET.Element(
        "hierarchy",
        {
            "backend": "window_view_dump",
            "entry": entry_name,
            "text-available": "false",
            "content-desc-available": "false",
        },
    )
    for node in nodes:
        ET.SubElement(
            hierarchy,
            "node",
            {
                "index": str(node.index),
                "path": node.path,
                "text": "",
                "content-desc": "",
                "resource-id": node.resource_id,
                "class": node.class_name,
                "package": node.package_name,
                "bounds": (
                    f"[{node.bounds.left},{node.bounds.top}]"
                    f"[{node.bounds.right},{node.bounds.bottom}]"
                ),
                "clickable": str(node.clickable).lower(),
                "long-clickable": "false",
                "scrollable": str(node.scrollable).lower(),
                "focusable": str(node.focusable).lower(),
                "focused": str(node.focused).lower(),
                "editable": str(node.editable).lower(),
                "enabled": str(node.enabled).lower(),
                "checkable": str(node.checkable).lower(),
                "selected": str(node.selected).lower(),
                "checked": str(node.checked).lower(),
            },
        )
    ET.indent(hierarchy, space="  ")
    return ET.tostring(hierarchy, encoding="unicode", xml_declaration=True)


def parse_bounds(value: str) -> Rect | None:
    match = BOUNDS_PATTERN.match(value.strip())
    if not match:
        return None
    rect = Rect(*(int(part) for part in match.groups()))
    return rect if rect.width > 0 and rect.height > 0 else None


def read_png_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ControlError("SCREENSHOT_INVALID", "Invalid PNG header.", exit_code=3)
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def unique_nodes_by_anchor(nodes: Iterable[UiNode]) -> dict[tuple[str, ...], UiNode]:
    grouped: dict[tuple[str, ...], list[UiNode]] = {}
    for node in nodes:
        key = node.anchor_key()
        if key is not None:
            grouped.setdefault(key, []).append(node)
    return {key: values[0] for key, values in grouped.items() if len(values) == 1}


def reconcile_observation_foreground(
    foreground: ForegroundInfo,
    nodes: Iterable[UiNode],
    *,
    root_package: str | None = None,
) -> ForegroundInfo:
    visible_package = (root_package or "").strip()
    if not visible_package:
        node_packages = {node.package_name for node in nodes if node.package_name}
        if len(node_packages) == 1:
            visible_package = next(iter(node_packages))
    if not visible_package or visible_package == foreground.package:
        return foreground
    return ForegroundInfo(package=visible_package, component="")


def _bool_attr(element: ET.Element, name: str, default: bool = False) -> bool:
    raw = element.attrib.get(name)
    if raw is None:
        return default
    return raw.lower() == "true"


def _optional_rect(value: Any) -> Rect | None:
    return Rect.from_dict(value) if isinstance(value, dict) else None


def _optional_string(value: Any) -> str | None:
    text = str(value) if value is not None else ""
    return text or None


def _replace_observation_path(observation: Observation, path: Path) -> Observation:
    return Observation(
        observation_id=observation.observation_id,
        created_at=observation.created_at,
        serial=observation.serial,
        foreground=observation.foreground,
        display=observation.display,
        xml_sha256=observation.xml_sha256,
        nodes=observation.nodes,
        truncated=observation.truncated,
        backend=observation.backend,
        text_available=observation.text_available,
        desc_available=observation.desc_available,
        screenshot_path=observation.screenshot_path,
        screenshot_width=observation.screenshot_width,
        screenshot_height=observation.screenshot_height,
        xml_path=observation.xml_path,
        observation_path=str(path.expanduser().resolve()),
        raw_hierarchy_path=observation.raw_hierarchy_path,
        service_session_id=observation.service_session_id,
        content_generation=observation.content_generation,
        expires_at=observation.expires_at,
    )
