"""Authenticated host client and observation adapter for the Android companion."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import socket
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .adb import AdbClient
from .errors import ControlError
from .observation import (
    Observation,
    UiNode,
    read_png_dimensions,
    reconcile_observation_foreground,
)


PROTOCOL_VERSION = 2
COMPANION_PACKAGE = "dev.jaxson.adbcontrol.companion"
COMPANION_COMPONENT = f"{COMPANION_PACKAGE}/.MainActivity"
ACCESSIBILITY_COMPONENT = (
    f"{COMPANION_PACKAGE}/"
    "dev.jaxson.adbcontrol.companion.ControlAccessibilityService"
)
SHORT_ACCESSIBILITY_COMPONENT = (
    f"{COMPANION_PACKAGE}/.ControlAccessibilityService"
)
PAIRING_URI = f"content://{COMPANION_PACKAGE}.pairing"
ABSTRACT_SOCKET = "adb-control-companion-v1"
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
COMPANION_BACKEND = "companion_accessibility"


class CompanionUnavailable(Exception):
    """The companion was not reachable before an action request was sent."""


@dataclass(frozen=True, slots=True)
class CompanionStatus:
    installed: bool
    accessibility_enabled: bool
    reachable: bool
    compatible: bool | None = None
    hello: dict[str, Any] | None = None
    unavailable_reason: str | None = None
    protocol_error: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "installed": self.installed,
            "accessibility_enabled": self.accessibility_enabled,
            "reachable": self.reachable,
            "compatible": self.compatible,
            "hello": self.hello,
            "unavailable_reason": self.unavailable_reason,
            "protocol_error": self.protocol_error,
        }


class CompanionTokenStore:
    """Persists one random host token per exact ADB serial with owner-only permissions."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or Path.home() / ".adb-control" / "companion").expanduser()

    def token(self, serial: str) -> str:
        path = self._path(serial)
        if path.exists():
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
                token = str(value.get("token", ""))
            except (OSError, json.JSONDecodeError) as failure:
                raise ControlError(
                    "COMPANION_TOKEN_READ_FAILED",
                    f"Failed to read the companion host token: {failure}",
                    {"path": str(path)},
                    exit_code=3,
                ) from failure
            if len(token) >= 32:
                return token
            raise ControlError(
                "COMPANION_TOKEN_INVALID",
                "The persisted companion host token is invalid.",
                {"path": str(path)},
                exit_code=3,
            )
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.root, 0o700)
        token = secrets.token_urlsafe(32)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps({"token": token}, indent=2) + "\n",
            encoding="utf-8",
        )
        os.chmod(temporary, 0o600)
        temporary.replace(path)
        os.chmod(path, 0o600)
        return token

    def _path(self, serial: str) -> Path:
        digest = hashlib.sha256(serial.encode("utf-8")).hexdigest()[:20]
        return self.root / f"{digest}.json"


class CompanionClient:
    """Calls the on-device localabstract RPC endpoint through a temporary ADB forward."""

    def __init__(
        self,
        adb: AdbClient,
        serial: str,
        *,
        token_store: CompanionTokenStore | None = None,
        timeout_seconds: float = 8.0,
    ) -> None:
        self.adb = adb
        self.serial = serial
        self.token_store = token_store or CompanionTokenStore()
        self.timeout_seconds = timeout_seconds

    def status(self) -> CompanionStatus:
        installed = self._package_installed()
        if not installed:
            return CompanionStatus(False, False, False)
        enabled = self._accessibility_enabled()
        try:
            hello = self.call("hello", {})
        except CompanionUnavailable as failure:
            return CompanionStatus(installed, enabled, False, unavailable_reason=str(failure))
        except ControlError as failure:
            if failure.code != "COMPANION_PROTOCOL_MISMATCH":
                raise
            return CompanionStatus(
                installed,
                enabled,
                True,
                compatible=False,
                protocol_error=failure.to_dict(),
            )
        return CompanionStatus(installed, enabled, True, compatible=True, hello=hello)

    def call(
        self,
        operation: str,
        params: dict[str, Any],
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        request_id = uuid.uuid4().hex
        request = {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": request_id,
            "host_token": self.token_store.token(self.serial),
            "operation": operation,
            "params": params,
        }
        response = self._round_trip(request, timeout_seconds=timeout_seconds)
        if response.get("request_id") != request_id:
            raise ControlError(
                "COMPANION_PROTOCOL_ERROR",
                "Companion response request_id did not match the request.",
                exit_code=3,
            )
        if int(response.get("protocol_version", 0)) != PROTOCOL_VERSION:
            raise ControlError(
                "COMPANION_PROTOCOL_MISMATCH",
                "The companion protocol version is incompatible with this host controller.",
                {
                    "host": PROTOCOL_VERSION,
                    "companion": response.get("protocol_version"),
                },
                exit_code=3,
            )
        result = response.get("result")
        if response.get("ok") and isinstance(result, dict):
            return result
        code = str(response.get("code", "COMPANION_ACTION_FAILED"))
        return {
            "ok": False,
            "code": code,
            "message": str(response.get("message", "Companion action failed.")),
            **({"details": response["details"]} if "details" in response else {}),
        }

    def install(self, apk: Path) -> dict[str, Any]:
        resolved = apk.expanduser().resolve()
        if not resolved.is_file():
            raise ControlError(
                "COMPANION_APK_NOT_FOUND",
                "Companion APK does not exist.",
                {"path": str(resolved)},
                exit_code=2,
            )
        args = ["-s", self.serial, "install", "-r", str(resolved)]
        install = self.adb.run(args, timeout_seconds=120, check=False)
        if install.returncode != 0 or "Success" not in install.text:
            output = (install.text + "\n" + install.error_text).strip()
            message = install.error_text.strip() or install.text.strip() or "adb install failed."
            if "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in output:
                message = (
                    "The installed Companion uses a different signing certificate. "
                    "A one-time explicit uninstall is required before installing this release."
                )
            raise ControlError(
                "COMPANION_INSTALL_FAILED",
                message,
                {
                    "path": str(resolved),
                    "returncode": install.returncode,
                    "output": output[-2_000:],
                },
                exit_code=3,
            )
        pairing = self.pair()
        launch = self.adb.shell(
            self.serial,
            ["am", "start", "-W", "-n", COMPANION_COMPONENT],
            timeout_seconds=20,
            check=False,
        )
        launch_output = (launch.text + "\n" + launch.error_text).strip()
        if launch.returncode != 0 or "Status: ok" not in launch_output:
            raise ControlError(
                "COMPANION_ACTIVITY_OPEN_FAILED",
                "Companion was installed and paired, but its setup activity did not start.",
                {
                    "path": str(resolved),
                    "package": COMPANION_PACKAGE,
                    "pairing": pairing,
                    "returncode": launch.returncode,
                    "output": launch_output[-2_000:],
                },
                exit_code=3,
            )
        return {
            "ok": True,
            "tool": "install_companion",
            "serial": self.serial,
            "package": COMPANION_PACKAGE,
            "apk": str(resolved),
            "install_output": install.text.strip(),
            "pairing": pairing,
            "next_step": (
                "Enable ADB Control Companion in Android Accessibility settings, then run "
                "companion-status. Root authorization remains optional and may be requested "
                "only by explicitly allowed typed Root operations."
            ),
        }

    def pair(self) -> dict[str, Any]:
        token = self.token_store.token(self.serial)
        result = self.adb.shell(
            self.serial,
            [
                "content",
                "call",
                "--uri",
                PAIRING_URI,
                "--method",
                "pair",
                "--arg",
                token,
            ],
            timeout_seconds=15,
            check=False,
        )
        output = (result.text + "\n" + result.error_text).strip()
        if result.returncode != 0 or "paired=true" not in output:
            raise ControlError(
                "COMPANION_PAIR_FAILED",
                "The shell-only Companion pairing Provider rejected the host token.",
                {"returncode": result.returncode, "output": output[-2_000:]},
                exit_code=3,
            )
        return {
            "method": "ADB_SHELL_CONTENT_PROVIDER",
            "authority": PAIRING_URI,
        }

    def open_settings(self) -> dict[str, Any]:
        result = self.adb.shell(
            self.serial,
            ["am", "start", "-W", "-a", "android.settings.ACCESSIBILITY_SETTINGS"],
            timeout_seconds=20,
            check=False,
        )
        output = (result.text + "\n" + result.error_text).strip()
        if result.returncode != 0 or "Status: ok" not in output:
            raise ControlError(
                "ACCESSIBILITY_SETTINGS_OPEN_FAILED",
                output or "Android Accessibility settings did not start.",
                {"returncode": result.returncode, "output": output[-2_000:]},
                exit_code=3,
            )
        return {
            "ok": True,
            "tool": "open_companion_settings",
            "serial": self.serial,
            "delivered": True,
            "note": "The user must explicitly enable the companion Accessibility service.",
        }

    def _round_trip(
        self,
        request: dict[str, Any],
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        port: int | None = None
        sent = False
        timeout = timeout_seconds or self.timeout_seconds
        try:
            try:
                forward = self.adb.run(
                    [
                        "-s",
                        self.serial,
                        "forward",
                        "tcp:0",
                        f"localabstract:{ABSTRACT_SOCKET}",
                    ],
                    timeout_seconds=10,
                )
            except ControlError as failure:
                raise CompanionUnavailable(
                    f"adb forward failed before request send: {failure.message}"
                ) from failure
            try:
                port = int(forward.text.strip())
            except ValueError as failure:
                raise CompanionUnavailable(
                    f"adb forward did not return a local port: {forward.text.strip()!r}"
                ) from failure
            payload = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode(
                "utf-8"
            ) + b"\n"
            try:
                with socket.create_connection(
                    ("127.0.0.1", port), timeout=timeout
                ) as connection:
                    connection.settimeout(timeout)
                    sent = True
                    connection.sendall(payload)
                    raw = _receive_line(connection)
            except (OSError, TimeoutError) as failure:
                if not sent:
                    raise CompanionUnavailable(str(failure)) from failure
                raise ControlError(
                    "ACTION_OUTCOME_UNKNOWN",
                    "The Companion request was sent, but no complete result was received. "
                    "Observe again before deciding whether to retry.",
                    {"operation": request["operation"], "failure": str(failure)},
                    exit_code=5,
                ) from failure
            try:
                response = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as failure:
                raise ControlError(
                    "COMPANION_PROTOCOL_ERROR",
                    f"Companion returned invalid JSON: {failure}",
                    exit_code=3,
                ) from failure
            if not isinstance(response, dict):
                raise ControlError(
                    "COMPANION_PROTOCOL_ERROR",
                    "Companion response must be a JSON object.",
                    exit_code=3,
                )
            return response
        finally:
            if port is not None:
                self.adb.run(
                    ["-s", self.serial, "forward", "--remove", f"tcp:{port}"],
                    timeout_seconds=10,
                    check=False,
                )

    def _package_installed(self) -> bool:
        result = self.adb.shell(
            self.serial,
            ["pm", "path", COMPANION_PACKAGE],
            timeout_seconds=10,
            check=False,
        )
        return result.returncode == 0 and "package:" in result.text

    def _accessibility_enabled(self) -> bool:
        result = self.adb.shell(
            self.serial,
            ["settings", "get", "secure", "enabled_accessibility_services"],
            timeout_seconds=10,
            check=False,
        )
        enabled = {component.strip() for component in result.text.split(":")}
        return bool(
            enabled & {ACCESSIBILITY_COMPONENT, SHORT_ACCESSIBILITY_COMPONENT}
        )


class CompanionObservationCapture:
    """Converts Companion Accessibility snapshots into the persisted host contract."""

    def __init__(
        self,
        adb: AdbClient,
        client: CompanionClient,
        artifact_root: Path,
    ) -> None:
        self.adb = adb
        self.client = client
        self.artifact_root = artifact_root.expanduser()

    def capture(
        self,
        serial: str,
        *,
        include_screenshot: bool,
        max_nodes: int,
        output_directory: Path | None = None,
    ) -> Observation:
        if not 1 <= max_nodes <= 500:
            raise ControlError(
                "INVALID_MAX_NODES",
                "max_nodes must be between 1 and 500.",
                {"max_nodes": max_nodes},
                exit_code=2,
            )
        result = self.client.call(
            "observe",
            {"include_screenshot": include_screenshot, "max_nodes": max_nodes},
        )
        if not result.get("ok"):
            raise ControlError(
                str(result.get("code", "COMPANION_OBSERVE_FAILED")),
                str(result.get("message", "Companion observation failed.")),
                result.get("details"),
                exit_code=5,
            )
        nodes = tuple(UiNode.from_dict(value) for value in result.get("nodes", []))
        screenshot = result.get("screenshot") or {}
        encoded = screenshot.get("png_base64")
        if include_screenshot and not encoded:
            raise ControlError(
                str(screenshot.get("code", "SCREENSHOT_INVALID")),
                str(
                    screenshot.get(
                        "message",
                        "Companion did not return the requested screenshot.",
                    )
                ),
                screenshot,
                exit_code=5,
            )
        raw_snapshot = dict(result)
        raw_snapshot["screenshot"] = {
            key: value for key, value in screenshot.items() if key != "png_base64"
        }
        raw_bytes = (
            json.dumps(raw_snapshot, ensure_ascii=False, sort_keys=True).encode("utf-8")
            + b"\n"
        )
        hierarchy_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        created_at = datetime.now(timezone.utc).isoformat()
        snapshot_id = str(result["snapshot_id"])
        directory = self._create_output_directory(output_directory, snapshot_id)
        raw_path = directory / "companion-snapshot.json"
        raw_path.write_bytes(raw_bytes)

        screenshot_path: str | None = None
        screenshot_width: int | None = None
        screenshot_height: int | None = None
        if encoded:
            try:
                png = base64.b64decode(str(encoded), validate=True)
            except (ValueError, TypeError) as failure:
                raise ControlError(
                    "SCREENSHOT_INVALID",
                    f"Companion screenshot base64 is invalid: {failure}",
                    exit_code=3,
                ) from failure
            screenshot_width, screenshot_height = read_png_dimensions(png)
            screenshot_file = directory / "screenshot.png"
            screenshot_file.write_bytes(png)
            screenshot_path = str(screenshot_file.resolve())

        observation_path = directory / "observation.json"
        foreground = reconcile_observation_foreground(
            self.adb.foreground_info(serial),
            nodes,
            root_package=str(result.get("package") or ""),
        )
        observation = Observation(
            observation_id=snapshot_id,
            created_at=created_at,
            serial=serial,
            foreground=foreground,
            display=self.adb.display_info(serial),
            xml_sha256=hierarchy_sha256,
            nodes=nodes,
            truncated=bool(result.get("ui_tree_truncated", False)),
            backend=COMPANION_BACKEND,
            text_available=True,
            desc_available=True,
            screenshot_path=screenshot_path,
            screenshot_width=screenshot_width,
            screenshot_height=screenshot_height,
            observation_path=str(observation_path.resolve()),
            raw_hierarchy_path=str(raw_path.resolve()),
            service_session_id=str(result["service_session_id"]),
            content_generation=int(result["content_generation"]),
            expires_at=str(result["expires_at"]),
        )
        temporary = directory / ".observation.json.tmp"
        temporary.write_text(
            json.dumps(observation.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(observation_path)
        return observation

    def _create_output_directory(self, requested: Path | None, snapshot_id: str) -> Path:
        directory = requested.expanduser() if requested else (
            self.artifact_root
            / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{snapshot_id[:8]}"
        )
        if directory.exists():
            raise ControlError(
                "ARTIFACT_DIRECTORY_EXISTS",
                "Observation output directory already exists; choose a new path.",
                {"path": str(directory)},
                exit_code=2,
            )
        directory.mkdir(parents=True, exist_ok=False)
        return directory


def companion_node_params(observation: Observation, index: int) -> dict[str, Any]:
    if observation.backend != COMPANION_BACKEND:
        raise ControlError(
            "CROSS_BACKEND_NODE",
            "Only Companion observations can be executed by the Companion backend.",
            {"backend": observation.backend},
            exit_code=4,
        )
    if not observation.service_session_id or observation.content_generation is None:
        raise ControlError(
            "COMPANION_OBSERVATION_INVALID",
            "The Companion observation is missing its service session context.",
            exit_code=4,
        )
    observation.node(index)
    return {
        "snapshot_id": observation.observation_id,
        "service_session_id": observation.service_session_id,
        "content_generation": observation.content_generation,
        "index": index,
    }


def _receive_line(connection: socket.socket) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = connection.recv(min(65_536, MAX_RESPONSE_BYTES - size + 1))
        if not chunk:
            raise OSError("Companion closed the socket before the JSON line completed.")
        newline = chunk.find(b"\n")
        if newline >= 0:
            chunks.append(chunk[:newline])
            return b"".join(chunks)
        chunks.append(chunk)
        size += len(chunk)
        if size > MAX_RESPONSE_BYTES:
            raise OSError("Companion response exceeded the 32 MiB protocol limit.")
