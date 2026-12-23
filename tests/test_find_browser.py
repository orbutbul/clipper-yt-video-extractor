import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FINDER_PATH = ROOT / "scripts" / "find_browser.py"


def load_finder():
    spec = importlib.util.spec_from_file_location("clipper_find_browser", FINDER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_exe_from_quoted_command():
    finder = load_finder()
    path = finder._exe_from_command(r'"C:\Program Files\Mozilla Firefox\firefox.exe" -osint -url "%1"')
    assert path == Path(r"C:\Program Files\Mozilla Firefox\firefox.exe")


def test_windows_firefox_search_includes_local_appdata(tmp_path, monkeypatch):
    finder = load_finder()
    local = tmp_path / "Local"
    firefox = local / "Mozilla Firefox" / "firefox.exe"
    firefox.parent.mkdir(parents=True)
    firefox.write_bytes(b"firefox")
    monkeypatch.setattr(finder.shutil, "which", lambda _name: None)
    monkeypatch.setattr(finder, "_windows_reg_value", lambda *_args, **_kwargs: "")
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "Program Files x86"))
    monkeypatch.setenv("LOCALAPPDATA", str(local))

    found = finder.windows_firefox_paths()

    assert firefox in found


def test_macos_firefox_search_includes_user_applications(tmp_path, monkeypatch):
    finder = load_finder()
    app = tmp_path / "Applications" / "Firefox.app"
    app.mkdir(parents=True)
    monkeypatch.setattr(finder.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(finder.shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        finder.subprocess,
        "run",
        lambda *_args, **_kwargs: type("R", (), {"returncode": 1, "stdout": ""})(),
    )

    found = finder.macos_firefox_paths()

    assert app in found


def test_report_lists_firefox(monkeypatch):
    finder = load_finder()
    monkeypatch.setattr(finder, "firefox_paths", lambda: [Path("C:/Firefox/firefox.exe")])
    monkeypatch.setattr(finder, "default_browser", lambda: {"name": "firefox", "path": "C:/Firefox/firefox.exe"})
    monkeypatch.setattr(
        finder,
        "installed_browsers",
        lambda: [{"id": "firefox", "name": "Firefox", "installed": True, "path": "C:/Firefox/firefox.exe", "supported": True}],
    )

    payload = finder.report()

    assert payload["firefox_found"] is True
    assert payload["default_browser"]["name"] == "firefox"
    assert payload["browsers"][0]["id"] == "firefox"


def test_windows_chrome_search_includes_local_appdata(tmp_path, monkeypatch):
    finder = load_finder()
    local = tmp_path / "Local"
    chrome = local / "Google" / "Chrome" / "Application" / "chrome.exe"
    chrome.parent.mkdir(parents=True)
    chrome.write_bytes(b"chrome")
    monkeypatch.setattr(finder.shutil, "which", lambda _name: None)
    monkeypatch.setattr(finder, "_windows_reg_value", lambda *_args, **_kwargs: "")
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "Program Files x86"))
    monkeypatch.setenv("LOCALAPPDATA", str(local))

    found = finder.windows_chrome_paths()

    assert chrome in found
