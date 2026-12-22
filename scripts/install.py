"""Record the tools already on this computer, then install Clipper's Python packages."""

from __future__ import annotations

import argparse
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
