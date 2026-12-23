import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETUP_PATH = ROOT / "scripts" / "browser_setup.py"
FINDER_PATH = ROOT / "scripts" / "find_browser.py"
SNAPSHOT_PATH = ROOT / "scripts" / "tool_snapshot.py"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_setup():
    load_module("find_browser", FINDER_PATH)
    load_module("tool_snapshot", SNAPSHOT_PATH)
    return load_module("clipper_browser_setup", SETUP_PATH)


def test_choose_browser_saves_the_choice_and_registers_the_helper(tmp_path, monkeypatch):
    setup = load_setup()
    monkeypatch.setattr(setup, "settings_path", lambda: tmp_path / "settings.json")
    monkeypatch.setattr(setup, "register_native_host", lambda browser: tmp_path / f"{browser}.json")
    monkeypatch.setattr(
        setup.find_browser,
        "installed_browsers",
        lambda: [
            {"id": "firefox", "name": "Firefox", "installed": True, "path": "firefox", "supported": True},
            {"id": "chrome", "name": "Chrome", "installed": True, "path": "chrome", "supported": True},
        ],
    )
    monkeypatch.setattr(setup.find_browser, "default_browser", lambda: {"name": "firefox", "path": "firefox"})

    result = setup.choose_browser("chrome")

    assert result["ok"] is True
    assert result["chosen"] == "chrome"
    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert saved["browser"] == "chrome"
    assert "Load unpacked" in result["hint"]


def test_write_host_bat_uses_this_python_without_a_user_folder(tmp_path):
    setup = load_setup()
    path = setup.write_host_bat(r"C:\Python313\python.exe", host_directory=tmp_path)
    text = path.read_text(encoding="utf-8")

    assert path == tmp_path / "host.bat"
    assert r"C:\Python313\python.exe" in text
    assert "Users\\" not in text
    portable = setup.write_host_bat(host_directory=tmp_path / "portable")
    portable_text = portable.read_text(encoding="utf-8")
    assert "py -3" in portable_text
    assert "Users\\" not in portable_text


def test_choose_browser_rejects_safari(tmp_path, monkeypatch):
    setup = load_setup()
    monkeypatch.setattr(setup, "settings_path", lambda: tmp_path / "settings.json")
    monkeypatch.setattr(setup.find_browser, "installed_browsers", list)
    monkeypatch.setattr(setup.find_browser, "default_browser", dict)

    result = setup.choose_browser("safari")

    assert result["ok"] is False
