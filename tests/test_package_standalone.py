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
