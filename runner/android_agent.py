"""Read-only Windows Android Device Agent proof of concept.

This module inspects local Android tooling and ADB inventory. It deliberately
does not start emulators, install APKs, accept debugging keys, or run ARTEMIS.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
from typing import Any


def executable(name: str) -> str | None:
    return shutil.which(name)


def run(command: list[str], timeout: float = 5.0) -> tuple[int, str, str]:
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except (FileNotFoundError, OSError) as error:
        return 127, "", str(error)
    except subprocess.TimeoutExpired:
        return 124, "", "command timed out"
    return completed.returncode, completed.stdout, completed.stderr


def sdk_roots() -> list[str]:
    values = []
    for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        value = os.environ.get(key)
        if value and value not in values:
            values.append(value)
    if platform.system() == "Windows":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidate = str(Path(local) / "Android" / "Sdk")
            if candidate not in values:
                values.append(candidate)
    return values


def tool_report(name: str, command: list[str] | None = None) -> dict[str, Any]:
    path = executable(name)
    result: dict[str, Any] = {"name": name, "installed": path is not None, "path": path}
    if path and command:
        code, stdout, stderr = run(command)
        result.update({"check_exit_code": code, "version_output": (stdout or stderr).strip()[:240]})
    return result


def parse_devices(output: str) -> list[dict[str, Any]]:
    devices = []
    for line in output.splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices"):
            continue
        fields = line.split()
        if len(fields) < 2:
            continue
        serial, state = fields[0], fields[1]
        details: dict[str, str] = {}
        for field in fields[2:]:
            if ":" in field:
                key, value = field.split(":", 1)
                details[key] = value
        devices.append({
            "serial_masked": mask_serial(serial),
            "state": state if state in {"device", "unauthorized", "offline"} else "unknown",
            "model": details.get("model"),
            "product": details.get("product"),
            "transport": details.get("transport_id"),
            "executable": False,
        })
    return devices


def mask_serial(serial: str) -> str:
    if len(serial) <= 8:
        return "••••"
    return serial[:4] + "••••" + serial[-4:]


def discover() -> dict[str, Any]:
    adb = executable("adb")
    if not adb:
        return {"adb": {"installed": False, "path": None}, "devices": [], "status": "adb_unavailable"}
    code, stdout, stderr = run([adb, "devices", "-l"])
    if code != 0:
        return {"adb": {"installed": True, "path": adb, "check_exit_code": code, "error": stderr.strip()[:240]}, "devices": [], "status": "adb_error"}
    devices = parse_devices(stdout)
    return {"adb": {"installed": True, "path": adb, "check_exit_code": 0}, "devices": devices, "status": "ok"}


def inspect() -> dict[str, Any]:
    sdk = sdk_roots()
    emulator = executable("emulator")
    artemis = None
    try:
        import artemis  # type: ignore
        artemis = getattr(artemis, "__version__", "installed")
    except ImportError:
        pass
    report = {
        "agent": "bugnuke-windows-android-poc",
        "platform": platform.platform(),
        "execution_enabled": False,
        "sdk_roots": [{"path": value, "exists": Path(value).is_dir()} for value in sdk],
        "tools": [
            tool_report("adb", [executable("adb") or "adb", "version"]),
            tool_report("emulator", [emulator or "emulator", "-version"]),
            {"name": "artemis-python", "installed": artemis is not None, "version": artemis},
        ],
    }
    report["discovery"] = discover()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("inspect", "discover"), nargs="?", default="inspect")
    args = parser.parse_args()
    result = inspect() if args.command == "inspect" else discover()
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
