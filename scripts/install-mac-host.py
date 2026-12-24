"""Register Clipper's Firefox native host on this Mac."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "host" / "macos" / "clipper-host"
MANIFEST_DIR = Path.home() / "Library" / "Application Support" / "Mozilla" / "NativeMessagingHosts"
MANIFEST = MANIFEST_DIR / "com.clipper.host.json"
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import tool_snapshot


def main() -> None:
    if os.uname().sysname != "Darwin":
        raise SystemExit("This installer is for macOS.")
    snapshot = tool_snapshot.write_snapshot()
    print(f"Recorded the tools already on this computer in {snapshot}")
    if not HOST.is_file():
        raise SystemExit(f"Missing native host launcher: {HOST}")
    HOST.chmod(HOST.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "name": "com.clipper.host",
        "description": "Starts Clipper when the extension saves or chooses a folder",
        "path": str(HOST),
        "type": "stdio",
        "allowed_extensions": ["clipper@localhost"],
    }
    MANIFEST.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Registered {MANIFEST}")
    print(f"Host {HOST}")


if __name__ == "__main__":
    main()
