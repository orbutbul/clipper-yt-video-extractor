"""Resolve the folder Clipper runs from, including a frozen executable."""

from __future__ import annotations

import sys
from pathlib import Path


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    if frozen():
        return Path(sys.executable).resolve().parent
    here = Path(__file__).resolve().parent
    return here


def host_dir() -> Path:
    return app_root() / "host"


def ui_dist() -> Path:
    return app_root() / "ui" / "dist"
