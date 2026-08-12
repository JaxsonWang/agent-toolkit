"""Decode Android's encoded visible-window view hierarchy fallback."""

from __future__ import annotations

import io
import struct
import zipfile
from dataclasses import dataclass
from typing import Any

from .adb import ForegroundInfo
from .errors import ControlError


MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
MAX_ENTRY_BYTES = 16 * 1024 * 1024
SCROLLABLE_CLASS_PARTS = (
    "scrollview",
    "recyclerview",
    "listview",
    "gridview",
    "viewpager",
    "nestedscroll",
)


@dataclass(frozen=True, slots=True)
class WindowViewNode:
    path: str
    class_name: str
    resource_id: str
    package_name: str
    bounds: tuple[int, int, int, int]
    clickable: bool
    scrollable: bool
    focusable: bool
    focused: bool
    editable: bool
    enabled: bool
    checkable: bool
    selected: bool
    checked: bool
    action_bounds: tuple[int, int, int, int] | None
    scroll_bounds: tuple[int, int, int, int] | None


@dataclass(frozen=True, slots=True)
class WindowViewDump:
    entry_name: str
    nodes: tuple[WindowViewNode, ...]
    truncated: bool


class ViewHierarchyDecoder:
    """Decode values written by android.view.ViewHierarchyEncoder."""

    def __init__(self, data: bytes) -> None:
        self.stream = io.BytesIO(data)

    def decode_stream(self) -> tuple[int, int, dict[str, Any]]:
        try:
            _window_left_key = self._read_value()
            window_left = self._require_int(self._read_value())
            _window_top_key = self._read_value()
            window_top = self._require_int(self._read_value())
            root = self._read_value()
            property_index = self._read_value()
        except (EOFError, UnicodeDecodeError, ValueError, struct.error) as failure:
            raise ControlError(
                "WINDOW_VIEW_DUMP_INVALID",
                f"Failed to decode Android window hierarchy: {failure}",
                exit_code=3,
            ) from failure
        if not isinstance(root, dict) or not isinstance(property_index, dict):
            raise ControlError(
                "WINDOW_VIEW_DUMP_INVALID",
                "Encoded hierarchy root or property index is not a map.",
                exit_code=3,
            )
        if self.stream.read(1):
            raise ControlError(
                "WINDOW_VIEW_DUMP_INVALID",
                "Encoded hierarchy contains trailing bytes.",
                exit_code=3,
            )
        names = {
            key: value
            for key, value in property_index.items()
            if isinstance(key, int) and isinstance(value, str)
        }
        if not names:
            raise ControlError(
                "WINDOW_VIEW_DUMP_INVALID",
                "Encoded hierarchy has no property index.",
                exit_code=3,
            )
        return window_left, window_top, _name_properties(root, names)

    def _read_value(self) -> Any:
        tag = self.stream.read(1)
        if not tag:
            raise EOFError("unexpected end of encoded hierarchy")
        if tag == b"Z":
            return self._read_exact(1) != b"\x00"
        if tag == b"B":
            return struct.unpack(">b", self._read_exact(1))[0]
        if tag == b"S":
            return struct.unpack(">h", self._read_exact(2))[0]
        if tag == b"I":
            return struct.unpack(">i", self._read_exact(4))[0]
        if tag == b"J":
            return struct.unpack(">q", self._read_exact(8))[0]
        if tag == b"F":
            return struct.unpack(">f", self._read_exact(4))[0]
        if tag == b"D":
            return struct.unpack(">d", self._read_exact(8))[0]
        if tag == b"R":
            length = struct.unpack(">H", self._read_exact(2))[0]
            return self._read_exact(length).decode("utf-8", errors="strict")
        if tag == b"M":
            result: dict[int, Any] = {}
            while True:
                key = self._read_value()
                if key == 0:
                    return result
                if not isinstance(key, int):
                    raise ValueError("encoded map key is not an integer")
                result[key] = self._read_value()
        raise ValueError(f"unknown encoded value tag: {tag!r}")

    def _read_exact(self, length: int) -> bytes:
        data = self.stream.read(length)
        if len(data) != length:
            raise EOFError("truncated encoded value")
        return data

    @staticmethod
    def _require_int(value: Any) -> int:
        if not isinstance(value, int):
            raise ValueError("window offset is not an integer")
        return value


def parse_window_view_dump(
    archive_bytes: bytes,
    foreground: ForegroundInfo,
    max_nodes: int,
) -> WindowViewDump:
    if len(archive_bytes) > MAX_ARCHIVE_BYTES:
        raise ControlError(
            "WINDOW_VIEW_DUMP_TOO_LARGE",
            "Visible-window hierarchy archive exceeds the host safety limit.",
            {"bytes": len(archive_bytes), "limit": MAX_ARCHIVE_BYTES},
            exit_code=3,
        )
    try:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes))
    except (OSError, zipfile.BadZipFile) as failure:
        raise ControlError(
            "WINDOW_VIEW_DUMP_INVALID",
            f"Visible-window hierarchy is not a valid ZIP archive: {failure}",
            exit_code=3,
        ) from failure
    with archive:
        info = _select_foreground_entry(archive.infolist(), foreground)
        if info.file_size > MAX_ENTRY_BYTES:
            raise ControlError(
                "WINDOW_VIEW_ENTRY_TOO_LARGE",
                "Foreground window hierarchy exceeds the host safety limit.",
                {"entry": info.filename, "bytes": info.file_size, "limit": MAX_ENTRY_BYTES},
                exit_code=3,
            )
        try:
            encoded = archive.read(info)
        except (OSError, RuntimeError, zipfile.BadZipFile) as failure:
            raise ControlError(
                "WINDOW_VIEW_DUMP_INVALID",
                f"Failed to read foreground window hierarchy: {failure}",
                {"entry": info.filename},
                exit_code=3,
            ) from failure
    window_left, window_top, root = ViewHierarchyDecoder(encoded).decode_stream()
    package = foreground.package or _entry_package(info.filename)
    nodes, truncated = _flatten_views(
        root,
        package=package,
        window_left=window_left,
        window_top=window_top,
        max_nodes=max_nodes,
    )
    if not nodes:
        raise ControlError(
            "WINDOW_VIEW_FOREGROUND_EMPTY",
            "The foreground encoded hierarchy exposed no actionable or identifiable visible views.",
            {"entry": info.filename},
            exit_code=3,
        )
    return WindowViewDump(entry_name=info.filename, nodes=tuple(nodes), truncated=truncated)


def _select_foreground_entry(
    entries: list[zipfile.ZipInfo],
    foreground: ForegroundInfo,
) -> zipfile.ZipInfo:
    candidates = [entry for entry in entries if not entry.is_dir()]
    if not candidates:
        raise ControlError(
            "WINDOW_VIEW_DUMP_INVALID",
            "Visible-window hierarchy archive contains no window entries.",
            exit_code=3,
        )
    target_component = _normalize_component(foreground.component)
    if target_component:
        exact = [
            entry
            for entry in candidates
            if _normalize_component(_entry_target(entry.filename)) == target_component
        ]
        if len(exact) == 1:
            return exact[0]
    if foreground.package:
        package_matches = [
            entry
            for entry in candidates
            if _entry_package(entry.filename) == foreground.package
        ]
        if len(package_matches) == 1:
            return package_matches[0]
        if len(package_matches) > 1:
            raise ControlError(
                "WINDOW_VIEW_FOREGROUND_AMBIGUOUS",
                "Multiple visible window hierarchies match the foreground package.",
                {
                    "package": foreground.package,
                    "entries": [item.filename for item in package_matches],
                },
                exit_code=3,
            )
    raise ControlError(
        "WINDOW_VIEW_FOREGROUND_NOT_FOUND",
        "No encoded visible-window hierarchy matches the foreground component.",
        {
            "foreground": foreground.to_dict(),
            "entries": [entry.filename for entry in candidates[:30]],
        },
        exit_code=3,
    )


def _flatten_views(
    root: dict[str, Any],
    *,
    package: str,
    window_left: int,
    window_top: int,
    max_nodes: int,
) -> tuple[list[WindowViewNode], bool]:
    nodes: list[WindowViewNode] = []
    truncated = False
    viewport: tuple[int, int, int, int] | None = None

    def visit(
        properties: dict[str, Any],
        path: tuple[int, ...],
        parent_left: int,
        parent_top: int,
        parent_scroll_x: int,
        parent_scroll_y: int,
        inherited_click: tuple[int, int, int, int] | None,
        inherited_scroll: tuple[int, int, int, int] | None,
        inherited_visible: bool,
    ) -> None:
        nonlocal truncated, viewport
        if truncated:
            return
        left = parent_left + _int_property(properties, "layout:left") - parent_scroll_x
        top = parent_top + _int_property(properties, "layout:top") - parent_scroll_y
        left += round(_float_property(properties, "drawing:translationX"))
        top += round(_float_property(properties, "drawing:translationY"))
        width = max(0, _int_property(properties, "layout:width"))
        height = max(0, _int_property(properties, "layout:height"))
        bounds = (left, top, left + width, top + height)
        if viewport is None:
            viewport = bounds
        visible_bounds = _intersect_bounds(bounds, viewport)
        class_name = str(properties.get("meta:__name__", ""))
        resource_id = _normalize_resource_id(properties.get("id"), package)
        clickable = bool(properties.get("misc:clickable", False))
        scrollable = any(part in class_name.lower() for part in SCROLLABLE_CLASS_PARTS)
        editable = "edittext" in class_name.lower() or "autocompletetextview" in class_name.lower()
        visible = (
            inherited_visible
            and _int_property(properties, "misc:visibility") == 0
            and _float_property(properties, "drawing:alpha", 1.0) > 0.01
            and _float_property(properties, "drawing:transitionAlpha", 1.0) > 0.01
            and width > 0
            and height > 0
        )
        click_target = visible_bounds if clickable and visible_bounds else inherited_click
        scroll_target = visible_bounds if scrollable and visible_bounds else inherited_scroll
        focused = bool(properties.get("focus:isFocused", False))
        meaningful = bool(resource_id or clickable or scrollable or editable or focused)
        if visible and visible_bounds and meaningful:
            if len(nodes) >= max_nodes:
                truncated = True
                return
            nodes.append(
                WindowViewNode(
                    path="/".join(str(part) for part in path),
                    class_name=class_name,
                    resource_id=resource_id,
                    package_name=package,
                    bounds=visible_bounds,
                    clickable=clickable,
                    scrollable=scrollable,
                    focusable=bool(properties.get("focus:isFocusable", False)),
                    focused=focused,
                    editable=editable,
                    enabled=bool(properties.get("misc:enabled", True)),
                    checkable=bool(
                        properties.get("misc:checkable", "button:checked" in properties)
                    ),
                    selected=bool(properties.get("misc:selected", False)),
                    checked=bool(
                        properties.get("button:checked", properties.get("misc:checked", False))
                    ),
                    action_bounds=click_target,
                    scroll_bounds=scroll_target,
                )
            )
        child_count = max(0, _int_property(properties, "meta:__childCount__"))
        for child_index in range(child_count):
            child = properties.get(f"meta:__child__{child_index}")
            if isinstance(child, dict):
                visit(
                    child,
                    (*path, child_index),
                    left,
                    top,
                    _int_property(properties, "scrolling:scrollX"),
                    _int_property(properties, "scrolling:scrollY"),
                    click_target,
                    scroll_target,
                    visible,
                )

    visit(root, (0,), window_left, window_top, 0, 0, None, None, True)
    return nodes, truncated


def _intersect_bounds(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
) -> tuple[int, int, int, int] | None:
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[2], second[2])
    bottom = min(first[3], second[3])
    return (left, top, right, bottom) if right > left and bottom > top else None


def _name_properties(value: Any, names: dict[int, str]) -> Any:
    if isinstance(value, dict):
        return {
            names.get(key, f"unknown:{key}"): _name_properties(child, names)
            for key, child in value.items()
        }
    return value


def _entry_target(name: str) -> str:
    return name.split(" ", 1)[1].strip() if " " in name else name.strip()


def _entry_package(name: str) -> str:
    target = _entry_target(name)
    return target.split("/", 1)[0] if "/" in target else target


def _normalize_component(component: str) -> str:
    value = component.strip()
    if "/" not in value:
        return value
    package, activity = value.split("/", 1)
    if activity.startswith("."):
        activity = package + activity
    return f"{package}/{activity}"


def _normalize_resource_id(value: Any, package: str) -> str:
    if not isinstance(value, str):
        return ""
    resource_id = value.strip()
    if not resource_id or resource_id in {"NO_ID", "NO_IDS"}:
        return ""
    if resource_id.startswith("id/") and package:
        return f"{package}:{resource_id}"
    return resource_id


def _int_property(properties: dict[str, Any], name: str, default: int = 0) -> int:
    value = properties.get(name, default)
    return int(value) if isinstance(value, (int, float)) else default


def _float_property(properties: dict[str, Any], name: str, default: float = 0.0) -> float:
    value = properties.get(name, default)
    return float(value) if isinstance(value, (int, float)) else default
