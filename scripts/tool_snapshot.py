"""Record which shared tools were already on this computer before Clipper installed."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SHARED_TOOLS = ("python", "firefox", "node", "ffmpeg", "yt-dlp", "quickjs", "pywebview")
PROTECTED_TOOLS = ("python", "firefox", "node")


def is_windows() -> bool:
    return os.name == "nt"


def is_macos() -> bool:
    return sys.platform == "darwin"


def clipper_data_dir() -> Path:
    if is_windows():
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base / "Clipper"
    if is_macos():
        return Path.home() / "Library" / "Application Support" / "Clipper"
    state = Path(os.environ.get("XDG_STATE_HOME") or (Path.home() / ".local" / "state"))
    return state / "Clipper"


def snapshot_path() -> Path:
    return clipper_data_dir() / "install-state.json"


def which_tool(*names: str) -> str:
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return ""


def firefox_present() -> str:
    found = which_tool("firefox", "firefox.exe")
    if found:
        return found
    candidates = []
    if is_windows():
        for key in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(key, "").strip()
            if base:
                candidates.append(Path(base) / "Mozilla Firefox" / "firefox.exe")
    elif is_macos():
        candidates.extend(
            [
                Path("/Applications/Firefox.app"),
                Path.home() / "Applications" / "Firefox.app",
            ]
        )
    for path in candidates:
        if path.exists():
            return str(path)
    return ""


def pip_package_present(name: str) -> bool:
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "show", name],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def detect_tools() -> dict[str, dict[str, str | bool]]:
    python = sys.executable or which_tool("py", "python", "python3", "python.exe")
    yt_dlp = which_tool("yt-dlp", "yt-dlp.exe")
    tools = {
        "python": {"present": bool(python), "path": python},
        "firefox": {"present": bool(firefox_present()), "path": firefox_present()},
        "node": {
            "present": bool(which_tool("node", "node.exe")),
            "path": which_tool("node", "node.exe"),
        },
        "ffmpeg": {
            "present": bool(which_tool("ffmpeg", "ffmpeg.exe")),
            "path": which_tool("ffmpeg", "ffmpeg.exe"),
        },
        "yt-dlp": {
            "present": bool(yt_dlp) or pip_package_present("yt-dlp"),
            "path": yt_dlp,
        },
        "quickjs": {
            "present": bool(which_tool("qjs", "qjs.exe", "quickjs")),
            "path": which_tool("qjs", "qjs.exe", "quickjs"),
        },
        "pywebview": {
            "present": pip_package_present("pywebview"),
            "path": "",
        },
    }
    return tools


def read_snapshot() -> dict | None:
    path = snapshot_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("tools"), dict):
        return None
    return payload


def write_snapshot(tools: dict | None = None, *, overwrite: bool = False) -> Path:
    path = snapshot_path()
    if path.is_file() and not overwrite:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "tools": tools if tools is not None else detect_tools(),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def tool_was_present(snapshot: dict | None, name: str) -> bool | None:
    if snapshot is None:
        return None
    entry = snapshot.get("tools", {}).get(name)
    if not isinstance(entry, dict) or "present" not in entry:
        return None
    return bool(entry.get("present"))
