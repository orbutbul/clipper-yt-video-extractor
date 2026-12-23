"""Record the tools already on this computer, then install Clipper's Python packages."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import tool_snapshot


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Install Clipper's Python packages.")
    parser.add_argument(
        "--snapshot-only",
        action="store_true",
        help="Only record which shared tools are already installed.",
    )
    return parser.parse_args(argv)


def install_packages() -> int:
    requirements = ROOT / "requirements.txt"
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r", str(requirements)],
        timeout=300,
    )
    return result.returncode


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    path = tool_snapshot.write_snapshot()
    print(f"Recorded the tools already on this computer in {path}")
    try:
        import find_browser

        browser = find_browser.report()
        default = browser.get("default_browser") if isinstance(browser.get("default_browser"), dict) else {}
        if default:
            label = default.get("name") or "unknown"
            location = default.get("path") or default.get("bundle_id") or ""
            print(f"Default browser: {label}" + (f" ({location})" if location else ""))
        firefox = browser.get("firefox") if isinstance(browser.get("firefox"), list) else []
        if firefox:
            print("Firefox: " + firefox[0])
        else:
            print("Firefox was not found.")
    except (OSError, ValueError, ImportError) as error:
        print(f"Could not look up this computer's browser: {error}")
    if os.name == "nt":
        import browser_setup

        helper = browser_setup.write_host_bat(browser_setup.console_python())
        print(f"Wrote the browser helper launcher to {helper}")
    if args.snapshot_only:
        return 0
    status = install_packages()
    if status != 0:
        print("Could not install Clipper's Python packages.")
        return status
    print("Clipper's Python packages are installed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
