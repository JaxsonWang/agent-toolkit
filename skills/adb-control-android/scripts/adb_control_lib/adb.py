"""ADB process execution, device selection, and Android state parsing."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from .errors import ControlError


Runner = Callable[..., subprocess.CompletedProcess[bytes]]


@dataclass(frozen=True, slots=True)
class AdbResult:
    returncode: int
    stdout: bytes
    stderr: bytes

    @property
    def text(self) -> str:
        return self.stdout.decode("utf-8", errors="replace")

    @property
    def error_text(self) -> str:
        return self.stderr.decode("utf-8", errors="replace")


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    serial: str
    state: str
    attributes: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "serial": self.serial,
            "state": self.state,
            "attributes": dict(sorted(self.attributes.items())),
        }


@dataclass(frozen=True, slots=True)
class DisplayInfo:
    width: int
    height: int
    density: int | None
    rotation: int

    def to_dict(self) -> dict[str, int | None]:
        return {
            "width": self.width,
            "height": self.height,
            "density": self.density,
            "rotation": self.rotation,
        }


@dataclass(frozen=True, slots=True)
class ForegroundInfo:
    package: str
    component: str

    def to_dict(self) -> dict[str, str]:
        return {"package": self.package, "component": self.component}


class AdbClient:
    """Runs ADB without a host shell and enforces exact device selection."""

    def __init__(
        self,
        adb_path: str | None = None,
        timeout_seconds: float = 15.0,
        runner: Runner = subprocess.run,
    ) -> None:
        requested = adb_path or os.environ.get("ADB") or shutil.which("adb")
        if not requested:
            raise ControlError(
                "ADB_NOT_FOUND",
                "adb was not found; install Android Platform Tools or pass --adb.",
                exit_code=3,
            )
        self.adb_path = str(Path(requested).expanduser())
        self.timeout_seconds = timeout_seconds
        self._runner = runner

    def run(
        self,
        args: Sequence[str],
        *,
        timeout_seconds: float | None = None,
        check: bool = True,
    ) -> AdbResult:
        argv = (self.adb_path, *(str(value) for value in args))
        try:
            completed = self._runner(
                argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout_seconds or self.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as failure:
            raise ControlError(
                "ADB_TIMEOUT",
                "ADB command timed out.",
                {"argv": list(argv), "timeout_seconds": failure.timeout},
                exit_code=3,
            ) from failure
        except OSError as failure:
            raise ControlError(
                "ADB_EXEC_FAILED",
                f"Failed to execute adb: {failure}",
                {"argv": list(argv)},
                exit_code=3,
            ) from failure

        result = AdbResult(
            returncode=completed.returncode,
            stdout=completed.stdout or b"",
            stderr=completed.stderr or b"",
        )
        if check and result.returncode != 0:
            raise ControlError(
                "ADB_COMMAND_FAILED",
                result.error_text.strip() or result.text.strip() or "ADB command failed.",
                {"argv": list(argv), "returncode": result.returncode},
                exit_code=3,
            )
        return result

    def list_devices(self) -> list[DeviceInfo]:
        result = self.run(["devices", "-l"])
        return parse_devices(result.text)

    def resolve_serial(self, requested_serial: str | None = None) -> str:
        explicit = (requested_serial or os.environ.get("ANDROID_SERIAL") or "").strip()
        devices = self.list_devices()
        if explicit:
            match = next((device for device in devices if device.serial == explicit), None)
            if match is None:
                raise ControlError(
                    "DEVICE_NOT_FOUND",
                    "The requested Android device is not present in adb devices -l.",
                    {"serial": explicit, "devices": [item.to_dict() for item in devices]},
                    exit_code=3,
                )
            if match.state != "device":
                raise ControlError(
                    "DEVICE_NOT_READY",
                    f"The requested device is in state {match.state!r}.",
                    {"serial": explicit, "state": match.state},
                    exit_code=3,
                )
            return explicit

        ready = [device for device in devices if device.state == "device"]
        if not ready:
            raise ControlError(
                "NO_READY_DEVICE",
                "No ready Android device is connected through ADB.",
                {"devices": [item.to_dict() for item in devices]},
                exit_code=3,
            )
        if len(ready) > 1:
            raise ControlError(
                "MULTIPLE_DEVICES",
                "Multiple ready Android devices are connected; pass --serial or set "
                "ANDROID_SERIAL.",
                {"devices": [item.to_dict() for item in ready]},
                exit_code=3,
            )
        return ready[0].serial

    def shell(
        self,
        serial: str,
        args: Sequence[str],
        *,
        timeout_seconds: float | None = None,
        check: bool = True,
    ) -> AdbResult:
        command = quote_remote_command(args)
        return self.run(
            ["-s", serial, "shell", command],
            timeout_seconds=timeout_seconds,
            check=check,
        )

    def exec_out(
        self,
        serial: str,
        args: Sequence[str],
        *,
        timeout_seconds: float | None = None,
        check: bool = True,
    ) -> AdbResult:
        command = quote_remote_command(args)
        return self.run(
            ["-s", serial, "exec-out", command],
            timeout_seconds=timeout_seconds,
            check=check,
        )

    def get_prop(self, serial: str, name: str) -> str:
        return self.shell(serial, ["getprop", name]).text.strip()

    def display_info(self, serial: str) -> DisplayInfo:
        size_text = self.shell(serial, ["wm", "size"]).text
        density_text = self.shell(serial, ["wm", "density"], check=False).text
        rotation_text = self.shell(
            serial,
            ["dumpsys", "input"],
            timeout_seconds=10,
            check=False,
        ).text
        width, height = parse_display_size(size_text)
        density = parse_density(density_text)
        rotation = parse_rotation(rotation_text)
        if rotation is None:
            settings_rotation = self.shell(
                serial,
                ["settings", "get", "system", "user_rotation"],
                check=False,
            ).text
            rotation = parse_rotation(settings_rotation) or 0
        if rotation in {1, 3} and height > width:
            width, height = height, width
        return DisplayInfo(width=width, height=height, density=density, rotation=rotation)

    def foreground_info(self, serial: str) -> ForegroundInfo:
        window = self.shell(
            serial,
            ["dumpsys", "window"],
            timeout_seconds=10,
            check=False,
        ).text
        parsed = parse_foreground(window)
        if parsed.package:
            return parsed
        activities = self.shell(
            serial,
            ["dumpsys", "activity", "activities"],
            timeout_seconds=10,
            check=False,
        ).text
        return parse_foreground(activities)


def parse_devices(output: str) -> list[DeviceInfo]:
    devices: list[DeviceInfo] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("List of devices attached") or line.startswith("*"):
            continue
        fields = line.split()
        if len(fields) < 2:
            continue
        serial, state = fields[0], fields[1]
        attributes: dict[str, str] = {}
        for field_value in fields[2:]:
            if ":" not in field_value:
                continue
            key, value = field_value.split(":", 1)
            attributes[key] = value
        devices.append(DeviceInfo(serial=serial, state=state, attributes=attributes))
    return devices


def parse_display_size(output: str) -> tuple[int, int]:
    matches = re.findall(r"(?:Physical|Override) size:\s*(\d+)x(\d+)", output)
    if not matches:
        matches = re.findall(r"\b(\d{2,5})x(\d{2,5})\b", output)
    if not matches:
        raise ControlError(
            "DISPLAY_SIZE_UNAVAILABLE",
            "Unable to parse Android display size.",
            {"output": output[:500]},
            exit_code=3,
        )
    width, height = matches[-1]
    return int(width), int(height)


def parse_density(output: str) -> int | None:
    matches = re.findall(r"(?:Physical|Override) density:\s*(\d+)", output)
    if not matches:
        matches = re.findall(r"\b(\d{2,5})\b", output)
    return int(matches[-1]) if matches else None


def parse_rotation(output: str) -> int | None:
    degree_patterns = (
        r"\bInputDeviceOrientation:\s*Rotation(0|90|180|270)\b",
        r"\bmCurrentRotation=ROTATION_(0|90|180|270)\b",
    )
    for pattern in degree_patterns:
        match = re.search(pattern, output, flags=re.MULTILINE)
        if match:
            return {0: 0, 90: 1, 180: 2, 270: 3}[int(match.group(1))]
    patterns = (
        r"Viewport\s+INTERNAL:.*?\borientation=([0-3])\b",
        r"\bSurfaceOrientation:\s*([0-3])\b",
        r"\bInputDeviceOrientation:\s*Rotation([0-3])\b",
        r"\bmCurrentRotation=([0-3])\b",
        r"\brotation\s+([0-3])\b",
        r"^\s*([0-3])\s*$",
    )
    for pattern in patterns:
        match = re.search(pattern, output, flags=re.MULTILINE)
        if match:
            return int(match.group(1))
    return None


def parse_foreground(output: str) -> ForegroundInfo:
    if re.search(r"(?m)^\s*mCurrentFocus=.*\bNotificationShade}\s*$", output):
        return ForegroundInfo(package="com.android.systemui", component="")
    patterns = (
        r"mCurrentFocus=.*?\s([A-Za-z0-9._]+/[A-Za-z0-9._$]+)",
        r"mFocusedApp=.*?\s([A-Za-z0-9._]+/[A-Za-z0-9._$]+)",
        r"mResumedActivity:.*?\s([A-Za-z0-9._]+/[A-Za-z0-9._$]+)",
        r"topResumedActivity=.*?\s([A-Za-z0-9._]+/[A-Za-z0-9._$]+)",
    )
    for pattern in patterns:
        match = re.search(pattern, output)
        if match:
            component = match.group(1)
            return ForegroundInfo(package=component.split("/", 1)[0], component=component)
    return ForegroundInfo(package="", component="")


def quote_remote_command(args: Sequence[str]) -> str:
    """Build one remote shell command while preserving every argument boundary."""
    if not args:
        raise ControlError(
            "EMPTY_ADB_SHELL_COMMAND",
            "ADB shell command must contain at least one argument.",
            exit_code=2,
        )
    return " ".join(shlex.quote(str(value)) for value in args)
