"""Find the default browser and Firefox on Windows and macOS."""

from __future__ import annotations

import json
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def is_windows() -> bool:
    return os.name == "nt"


def is_macos() -> bool:
    return sys.platform == "darwin"


def _existing(paths: list[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        try:
            resolved = path.expanduser()
        except OSError:
            continue
        if resolved.exists() and resolved not in found:
            found.append(resolved)
    return found


def _windows_reg_value(root: object, path: str, name: str | None = None) -> str:
    try:
        import winreg
    except ImportError:
        return ""
    try:
        with winreg.OpenKey(root, path) as key:
            value, _ = winreg.QueryValueEx(key, name)
    except OSError:
        return ""
    return str(value or "").strip()


def _exe_from_command(command: str) -> Path | None:
    text = command.strip()
    if not text:
        return None
    if text.startswith('"'):
        end = text.find('"', 1)
        raw = text[1:end] if end > 1 else text.strip('"')
    else:
        raw = text.split(" ", 1)[0]
    return Path(raw)


def windows_default_browser() -> dict[str, str]:
    try:
        import winreg
    except ImportError:
        return {}
    prog_id = _windows_reg_value(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice",
        "ProgId",
    )
    if not prog_id:
        prog_id = _windows_reg_value(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice",
            "ProgId",
        )
    command = ""
    if prog_id:
        command = _windows_reg_value(winreg.HKEY_CLASSES_ROOT, prog_id + r"\shell\open\command")
    exe = _exe_from_command(command) if command else None
    name = ""
    lowered = (prog_id + " " + command).lower()
    if "firefox" in lowered:
        name = "firefox"
    elif "chrome" in lowered:
        name = "chrome"
    elif "msedge" in lowered or "edge" in lowered:
        name = "edge"
    elif "brave" in lowered:
        name = "brave"
    elif exe is not None:
        name = exe.stem.lower()
    return {
        "name": name,
        "prog_id": prog_id,
        "path": str(exe) if exe is not None else "",
    }


def macos_default_browser() -> dict[str, str]:
    try:
        raw = subprocess.run(
            ["defaults", "export", "com.apple.LaunchServices/com.apple.launchservices.secure", "-"],
            capture_output=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if raw.returncode != 0 or not raw.stdout:
        return {}
    try:
        payload = plistlib.loads(raw.stdout)
    except plistlib.InvalidFileException:
        return {}
    handlers = payload.get("LSHandlers") if isinstance(payload, dict) else None
    if not isinstance(handlers, list):
        return {}
    bundle = ""
    for item in handlers:
        if not isinstance(item, dict):
            continue
        scheme = str(item.get("LSHandlerURLScheme") or "").lower()
        if scheme in {"https", "http"}:
            bundle = str(item.get("LSHandlerRoleAll") or item.get("LSHandlerRoleViewer") or "")
            if scheme == "https" and bundle:
                break
    if not bundle:
        return {}
    path = macos_app_for_bundle(bundle)
    name = "firefox" if "firefox" in bundle.lower() else bundle.split(".")[-1].lower()
    if "chrome" in bundle.lower():
        name = "chrome"
    elif "edgemac" in bundle.lower() or bundle.lower().endswith(".edge"):
        name = "edge"
    elif "brave" in bundle.lower():
        name = "brave"
    elif "safari" in bundle.lower():
        name = "safari"
    return {"name": name, "bundle_id": bundle, "path": path}


def macos_app_for_bundle(bundle_id: str) -> str:
    if not bundle_id:
        return ""
    try:
        result = subprocess.run(
            ["mdfind", f"kMDItemCFBundleIdentifier == '{bundle_id}'"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        result = None
    if result and result.returncode == 0:
        for line in result.stdout.splitlines():
            path = Path(line.strip())
            if path.suffix == ".app" and path.exists():
                return str(path)
    known = {
        "org.mozilla.firefox": [
            Path("/Applications/Firefox.app"),
            Path.home() / "Applications" / "Firefox.app",
        ],
        "com.google.chrome": [
            Path("/Applications/Google Chrome.app"),
            Path.home() / "Applications" / "Google Chrome.app",
        ],
        "com.microsoft.edgemac": [
            Path("/Applications/Microsoft Edge.app"),
            Path.home() / "Applications" / "Microsoft Edge.app",
        ],
        "com.apple.safari": [Path("/Applications/Safari.app")],
    }
    for path in known.get(bundle_id, []):
        if path.exists():
            return str(path)
    return ""


def windows_firefox_paths() -> list[Path]:
    candidates: list[Path] = []
    which = shutil.which("firefox") or shutil.which("firefox.exe")
    if which:
        candidates.append(Path(which))
    try:
        import winreg
    except ImportError:
        winreg = None  # type: ignore[assignment]
    if winreg is not None:
        app_path = _windows_reg_value(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\firefox.exe",
        )
        if app_path:
            candidates.append(Path(app_path))
        current = _windows_reg_value(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Mozilla\Mozilla Firefox",
            "CurrentVersion",
        )
        if current:
            path_to_exe = _windows_reg_value(
                winreg.HKEY_LOCAL_MACHINE,
                rf"SOFTWARE\Mozilla\Mozilla Firefox\{current}\Main",
                "PathToExe",
            )
            if path_to_exe:
                candidates.append(Path(path_to_exe))
        for root, hive in (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Mozilla\Mozilla Firefox"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Mozilla\Mozilla Firefox"),
        ):
            try:
                with winreg.OpenKey(root, hive) as key:
                    index = 0
                    while True:
                        try:
                            version = winreg.EnumKey(key, index)
                        except OSError:
                            break
                        index += 1
                        path_to_exe = _windows_reg_value(root, hive + rf"\{version}\Main", "PathToExe")
                        if path_to_exe:
                            candidates.append(Path(path_to_exe))
            except OSError:
                pass
    for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(key, "").strip()
        if not base:
            continue
        candidates.append(Path(base) / "Mozilla Firefox" / "firefox.exe")
        programs = Path(base) / "Programs" / "Mozilla Firefox" / "firefox.exe"
        candidates.append(programs)
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        candidates.append(Path(local) / "Mozilla Firefox" / "firefox.exe")
    return _existing(candidates)


def macos_firefox_paths() -> list[Path]:
    candidates = [
        Path("/Applications/Firefox.app"),
        Path.home() / "Applications" / "Firefox.app",
        Path("/Applications/Firefox Developer Edition.app"),
        Path("/Applications/Firefox Nightly.app"),
    ]
    try:
        result = subprocess.run(
            ["mdfind", "kMDItemCFBundleIdentifier == 'org.mozilla.firefox'"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        result = None
    if result and result.returncode == 0:
        for line in result.stdout.splitlines():
            candidates.append(Path(line.strip()))
    which = shutil.which("firefox")
    if which:
        candidates.append(Path(which))
    return _existing(candidates)


def firefox_paths() -> list[Path]:
    if is_windows():
        return windows_firefox_paths()
    if is_macos():
        return macos_firefox_paths()
    which = shutil.which("firefox")
    return _existing([Path(which)] if which else [])


def _windows_named_paths(exe_name: str, folders: list[tuple[str, ...]]) -> list[Path]:
    candidates: list[Path] = []
    which = shutil.which(exe_name) or shutil.which(exe_name.replace(".exe", ""))
    if which:
        candidates.append(Path(which))
    app_path = ""
    try:
        import winreg

        app_path = _windows_reg_value(
            winreg.HKEY_LOCAL_MACHINE,
            rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}",
        )
    except ImportError:
        app_path = ""
    if app_path:
        candidates.append(Path(app_path))
    for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(key, "").strip()
        if not base:
            continue
        for folder in folders:
            candidates.append(Path(base).joinpath(*folder) / exe_name)
    return _existing(candidates)


def windows_chrome_paths() -> list[Path]:
    return _windows_named_paths(
        "chrome.exe",
        [("Google", "Chrome", "Application"), ("Programs", "Google", "Chrome", "Application")],
    )


def windows_edge_paths() -> list[Path]:
    return _windows_named_paths(
        "msedge.exe",
        [("Microsoft", "Edge", "Application"), ("Programs", "Microsoft", "Edge", "Application")],
    )


def windows_brave_paths() -> list[Path]:
    return _windows_named_paths(
        "brave.exe",
        [
            ("BraveSoftware", "Brave-Browser", "Application"),
            ("Programs", "BraveSoftware", "Brave-Browser", "Application"),
        ],
    )


def _macos_app_paths(names: list[str], bundle_id: str) -> list[Path]:
    candidates = [Path("/Applications") / name for name in names]
    candidates.extend(Path.home() / "Applications" / name for name in names)
    found_bundle = macos_app_for_bundle(bundle_id)
    if found_bundle:
        candidates.append(Path(found_bundle))
    return _existing(candidates)


def chrome_paths() -> list[Path]:
    if is_windows():
        return windows_chrome_paths()
    if is_macos():
        return _macos_app_paths(["Google Chrome.app"], "com.google.chrome")
    which = shutil.which("google-chrome") or shutil.which("chrome")
    return _existing([Path(which)] if which else [])


def edge_paths() -> list[Path]:
    if is_windows():
        return windows_edge_paths()
    if is_macos():
        return _macos_app_paths(["Microsoft Edge.app"], "com.microsoft.edgemac")
    which = shutil.which("microsoft-edge") or shutil.which("msedge")
    return _existing([Path(which)] if which else [])


def brave_paths() -> list[Path]:
    if is_windows():
        return windows_brave_paths()
    if is_macos():
        return _macos_app_paths(["Brave Browser.app"], "com.brave.Browser")
    which = shutil.which("brave-browser") or shutil.which("brave")
    return _existing([Path(which)] if which else [])


def safari_paths() -> list[Path]:
    if is_macos():
        return _existing([Path("/Applications/Safari.app")])
    return []


def installed_browsers() -> list[dict[str, object]]:
    catalog = [
        ("firefox", "Firefox", firefox_paths, True),
        ("chrome", "Chrome", chrome_paths, True),
        ("edge", "Edge", edge_paths, True),
        ("brave", "Brave", brave_paths, True),
        ("safari", "Safari", safari_paths, False),
    ]
    rows: list[dict[str, object]] = []
    for browser_id, label, finder, supported in catalog:
        paths = [str(path) for path in finder()]
        if browser_id == "safari" and not paths:
            continue
        rows.append(
            {
                "id": browser_id,
                "name": label,
                "installed": bool(paths),
                "path": paths[0] if paths else "",
                "supported": supported,
            }
        )
    return rows


def firefox_install_dirs() -> list[Path]:
    dirs: list[Path] = []
    for path in firefox_paths():
        folder = path if path.is_dir() else path.parent
        if folder not in dirs:
            dirs.append(folder)
    return dirs


def default_browser() -> dict[str, str]:
    if is_windows():
        return windows_default_browser()
    if is_macos():
        return macos_default_browser()
    return {}


def report() -> dict[str, object]:
    firefox = [str(path) for path in firefox_paths()]
    browser = default_browser()
    return {
        "default_browser": browser,
        "firefox": firefox,
        "firefox_found": bool(firefox),
        "browsers": installed_browsers(),
    }


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    payload = report()
    if "--json" in args:
        print(json.dumps(payload, indent=2))
        return 0 if payload["firefox_found"] or payload["default_browser"] else 1
    browser = payload["default_browser"] if isinstance(payload["default_browser"], dict) else {}
    if browser:
        label = browser.get("name") or "unknown"
        location = browser.get("path") or browser.get("bundle_id") or ""
        print(f"Default browser: {label}" + (f" ({location})" if location else ""))
    else:
        print("Default browser: not found")
    firefox = payload["firefox"] if isinstance(payload["firefox"], list) else []
    if firefox:
        print("Firefox:")
        for path in firefox:
            print(f"  {path}")
    else:
        print("Firefox was not found.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
