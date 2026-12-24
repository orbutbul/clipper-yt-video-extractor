"""Paths and launch commands for source checkouts and frozen Clipper builds."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def install_root() -> Path:
    override = os.environ.get("CLIPPER_ROOT", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def app_data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or (Path.home() / ".local" / "state"))
    return base / "Clipper"


def state_dir() -> Path:
    override = os.environ.get("CLIPPER_STATE", "").strip()
    if override:
        path = Path(override).expanduser()
    elif is_frozen():
        path = app_data_dir() / "runtime"
    else:
        path = install_root() / "host"
    path.mkdir(parents=True, exist_ok=True)
    return path


def resource(*parts: str) -> Path:
    root = install_root().joinpath(*parts)
    if root.exists():
        return root
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        packed = Path(bundle).joinpath(*parts)
        if packed.exists():
            return packed
    return root


def clipper_argv(*args: str) -> list[str]:
    if is_frozen():
        return [str(Path(sys.executable).resolve()), *args]
    return [sys.executable, "-u", str(install_root() / "clipper.py"), *args]


def clipper_binary() -> Path | None:
    root = install_root()
    names = ("Clipper.exe", "Clipper", "clipper.exe", "clipper")
    for name in names:
        path = root / name
        if path.is_file():
            return path
    return None
