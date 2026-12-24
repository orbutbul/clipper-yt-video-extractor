"""Register Clipper's native messaging host for Firefox, Chrome, and Edge on this Mac."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "host" / "macos" / "clipper-host"
SUPPORT = Path.home() / "Library" / "Application Support"
FIREFOX_MANIFEST = SUPPORT / "Mozilla" / "NativeMessagingHosts" / "com.clipper.host.json"
CHROME_MANIFEST_DIRS = (
    SUPPORT / "Google" / "Chrome" / "NativeMessagingHosts",
    SUPPORT / "Chromium" / "NativeMessagingHosts",
    SUPPORT / "Microsoft Edge" / "NativeMessagingHosts",
)
CHROME_EXTENSION_ID = "kgekmmpoccjojaimikdjbamifdgdjfph"
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import tool_snapshot


def write_manifest(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Registered {path}")


def main() -> None:
    if os.uname().sysname != "Darwin":
        raise SystemExit("This installer is for macOS.")
    snapshot = tool_snapshot.write_snapshot()
    print(f"Recorded the tools already on this computer in {snapshot}")
    if not HOST.is_file():
        raise SystemExit(f"Missing native host launcher: {HOST}")
    HOST.chmod(HOST.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    write_manifest(
        FIREFOX_MANIFEST,
        {
            "name": "com.clipper.host",
            "description": "Starts Clipper when the extension saves or chooses a folder",
            "path": str(HOST),
            "type": "stdio",
            "allowed_extensions": ["clipper@localhost"],
        },
    )
    chrome_payload = {
        "name": "com.clipper.host",
        "description": "Starts Clipper when the extension saves or chooses a folder",
        "path": str(HOST),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{CHROME_EXTENSION_ID}/"],
    }
    for folder in CHROME_MANIFEST_DIRS:
        write_manifest(folder / "com.clipper.host.json", chrome_payload)
    print(f"Host {HOST}")


if __name__ == "__main__":
    main()
