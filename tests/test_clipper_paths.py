import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATHS = ROOT / "clipper_paths.py"


def load_paths():
    spec = importlib.util.spec_from_file_location("clipper_paths_test", PATHS)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_source_root_is_the_repo():
    paths = load_paths()
    assert paths.frozen() is False
    assert paths.app_root() == ROOT
    assert paths.host_dir() == ROOT / "host"
    assert paths.ui_dist() == ROOT / "ui" / "dist"


def test_frozen_root_is_the_executable_folder(monkeypatch, tmp_path):
    paths = load_paths()
    exe = tmp_path / "Clipper.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths.sys, "executable", str(exe))
    assert paths.frozen() is True
    assert paths.app_root() == tmp_path
    assert paths.host_dir() == tmp_path / "host"
