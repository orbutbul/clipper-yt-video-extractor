"""Remember the browser Clipper should use and register its native helper."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS.parent) not in sys.path:
    sys.path.insert(0, str(SCRIPTS.parent))
from clipper_paths import app_root, frozen, host_dir

ROOT = app_root()
HOST_DIR = host_dir()
HOST_NAME = "com.clipper.host"
FIREFOX_ADDON_ID = "clipper@localhost"
CHROME_EXTENSION_ID = "kgekmmpoccjojaimikdjbamifdgdjfph"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import find_browser
import tool_snapshot

SUPPORTED = ("firefox", "chrome", "edge", "brave")


def settings_path() -> Path:
    return tool_snapshot.clipper_data_dir() / "settings.json"


def read_settings() -> dict:
    try:
        payload = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def write_settings(payload: dict) -> Path:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def chosen_browser() -> str:
    saved = str(read_settings().get("browser") or "").strip().lower()
    if saved in SUPPORTED:
        return saved
    detected = str(find_browser.default_browser().get("name") or "").strip().lower()
    if detected in SUPPORTED:
        return detected
    for row in find_browser.installed_browsers():
        if row.get("supported") and row.get("installed"):
            return str(row["id"])
    return "firefox"


def console_python() -> str:
    exe = Path(sys.executable or "")
    if exe.name.lower() == "pythonw.exe":
        sibling = exe.with_name("python.exe")
        if sibling.is_file():
            return str(sibling)
    if exe.is_file():
        return str(exe)
    return "python"


def host_bat_text(python: str | None = None) -> str:
    if python:
        return f'@echo off\n"{python}" -u "%~dp0host.py"\n'
    return (
        "@echo off\n"
        "where py >nul 2>&1\n"
        "if %errorlevel%==0 (\n"
        '  py -3 -u "%~dp0host.py"\n'
        "  exit /b %errorlevel%\n"
        ")\n"
        "where python >nul 2>&1\n"
        "if %errorlevel%==0 (\n"
        '  python -u "%~dp0host.py"\n'
        "  exit /b %errorlevel%\n"
        ")\n"
        "exit /b 1\n"
    )


def write_host_bat(python: str | None = None, host_directory: Path | None = None) -> Path:
    folder = host_directory or HOST_DIR
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "host.bat"
    path.write_text(host_bat_text(python), encoding="utf-8", newline="\r\n")
    return path


def host_launcher() -> Path:
    if frozen():
        if os.name == "nt":
            return ROOT / "clipper-host.exe"
        return ROOT / "clipper-host"
    if os.name == "nt":
        exe = HOST_DIR / "windows" / "clipper-host.exe"
        if exe.is_file():
            return exe
        return HOST_DIR / "host.bat"
    return HOST_DIR / "macos" / "clipper-host"


def ensure_host_launcher() -> Path:
    launcher = host_launcher()
    if launcher.is_file():
        return launcher
    if os.name == "nt":
        script = SCRIPTS / "build-native-host.ps1"
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
            ],
            check=False,
            timeout=60,
            creationflags=NO_WINDOW,
        )
        launcher = host_launcher()
        if not launcher.is_file():
            launcher = write_host_bat(console_python())
    if not launcher.is_file():
        raise FileNotFoundError(f"Clipper's browser helper is missing: {launcher}")
    return launcher


def firefox_manifest(launcher: Path) -> dict:
    return {
        "name": HOST_NAME,
        "description": "Starts Clipper when the extension saves or chooses a folder",
        "path": str(launcher),
        "type": "stdio",
        "allowed_extensions": [FIREFOX_ADDON_ID],
    }


def chrome_manifest(launcher: Path) -> dict:
    return {
        "name": HOST_NAME,
        "description": "Starts Clipper when the extension saves or chooses a folder",
        "path": str(launcher),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{CHROME_EXTENSION_ID}/"],
    }


def windows_registry_key(browser: str) -> str:
    keys = {
        "firefox": rf"HKCU\Software\Mozilla\NativeMessagingHosts\{HOST_NAME}",
        "chrome": rf"HKCU\Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}",
        "edge": rf"HKCU\Software\Microsoft\Edge\NativeMessagingHosts\{HOST_NAME}",
        "brave": rf"HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\{HOST_NAME}",
    }
    return keys[browser]


def macos_manifest_dir(browser: str) -> Path:
    support = Path.home() / "Library" / "Application Support"
    folders = {
        "firefox": support / "Mozilla" / "NativeMessagingHosts",
        "chrome": support / "Google" / "Chrome" / "NativeMessagingHosts",
        "edge": support / "Microsoft Edge" / "NativeMessagingHosts",
        "brave": support / "BraveSoftware" / "Brave-Browser" / "NativeMessagingHosts",
    }
    return folders[browser]


def register_native_host(browser: str) -> Path:
    launcher = ensure_host_launcher()
    payload = firefox_manifest(launcher) if browser == "firefox" else chrome_manifest(launcher)
    if os.name == "nt":
        manifest = HOST_DIR / ("firefox.json" if browser == "firefox" else f"{browser}.json")
        manifest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        subprocess.run(
            ["reg", "add", windows_registry_key(browser), "/ve", "/d", str(manifest), "/f"],
            check=False,
            capture_output=True,
            timeout=8,
            creationflags=NO_WINDOW,
        )
        return manifest
    folder = macos_manifest_dir(browser)
    folder.mkdir(parents=True, exist_ok=True)
    manifest = folder / f"{HOST_NAME}.json"
    manifest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return manifest


def setup_hint(browser: str) -> str:
    extension = str(ROOT / "extension")
    if browser == "firefox":
        return (
            "Firefox needs the signed Clipper add-on for a permanent install. "
            "While developing, load extension/manifest.json from about:debugging."
        )
    pages = {
        "chrome": "chrome://extensions",
        "edge": "edge://extensions",
        "brave": "brave://extensions",
    }
    page = pages.get(browser, "chrome://extensions")
    return (
        f"Turn on Developer mode at {page}, choose Load unpacked, and pick {extension}. "
        "That unpacked add-on stays loaded after the browser restarts, as long as Developer mode stays on "
        "and the extension folder does not move."
    )


def browser_state() -> dict:
    chosen = chosen_browser()
    browsers = find_browser.installed_browsers()
    selected = next((row for row in browsers if row["id"] == chosen), None)
    return {
        "chosen": chosen,
        "default": find_browser.default_browser(),
        "browsers": browsers,
        "hint": setup_hint(chosen),
        "path": str((selected or {}).get("path") or ""),
        "extension": str(ROOT / "extension"),
    }


def choose_browser(browser: str) -> dict:
    wanted = str(browser or "").strip().lower()
    if wanted not in SUPPORTED:
        return {"ok": False, "error": "Clipper can use Firefox, Chrome, Edge, or Brave.", **browser_state()}
    settings = read_settings()
    settings["browser"] = wanted
    write_settings(settings)
    try:
        manifest = register_native_host(wanted)
    except (OSError, FileNotFoundError) as error:
        state = browser_state()
        state.update({"ok": False, "error": str(error)})
        return state
    state = browser_state()
    state.update({"ok": True, "manifest": str(manifest)})
    return state


if __name__ == "__main__":
    if "--write-host-bat" in sys.argv:
        print(write_host_bat(console_python() if os.name == "nt" else None))
    else:
        raise SystemExit("Pass --write-host-bat to write host/host.bat for this computer.")
