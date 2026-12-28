import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "package_standalone.py"


def load_packager():
    spec = importlib.util.spec_from_file_location("clipper_package_standalone", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_freeze_looks_in_the_host_folder_for_clipper_modules():
    packager = load_packager()
    command = packager.pyinstaller_base()
    assert str(ROOT / "host") in command
    for name in ("agent", "host", "pick_folder", "open_console", "server", "runtime"):
        assert name in command


def test_standalone_start_tells_the_user_to_leave_clipper_open():
    packager = load_packager()
    assert "Leave the Clipper window open" in packager.STANDALONE_START
    assert "LICENSE" in packager.PACKAGE_DOCS
    assert "README.md" in packager.PACKAGE_DOCS

