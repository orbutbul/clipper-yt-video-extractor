"""Remove Clipper from this computer.

Stops the local program, undoes Firefox and native-host setup, deletes the
Clipper folder and clips saved inside it, and removes shared tools only when
they were missing at install or a matching --remove flag is set.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import find_browser
import tool_snapshot

ROOT = Path(__file__).resolve().parent.parent
HOST_NAME = "com.clipper.host"
ADDON_ID = "clipper@localhost"
PIP_PACKAGES = ("clipper-yt-video-extractor", "yt-dlp", "pywebview")
FIREFOX_MARKERS = ("clipper.cfg", "clipper-autoconfig.js")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SHARED_TOOLS = tool_snapshot.SHARED_TOOLS
PROTECTED_TOOLS = tool_snapshot.PROTECTED_TOOLS
WINGET_IDS = {
    "ffmpeg": ("Gyan.FFmpeg", "ffmpeg"),
    "node": ("OpenJS.NodeJS.LTS", "OpenJS.NodeJS"),
    "python": ("Python.Python.3.13", "Python.Python.3.12", "Python.Python.3.11"),
    "firefox": ("Mozilla.Firefox",),
    "yt-dlp": ("yt-dlp.yt-dlp",),
    "quickjs": (),
    "pywebview": (),
}
BREW_NAMES = {
    "ffmpeg": "ffmpeg",
    "node": "node",
    "python": "python",
    "firefox": "firefox",
    "yt-dlp": "yt-dlp",
    "quickjs": "quickjs",
    "pywebview": "",
}
GENERATED_DIRS = (
    ".venv",
    "venv",
    "tools",
    "hidden-bin",
    "dist",
    "_work",
    ".pytest_cache",
    "ui/node_modules",
    "ui/dist",
    "installer/cache",
)
GENERATED_FILES = (
    "host/clipper-host.exe",
    "host/windows/clipper-host.exe",
    "host/firefox.json",
    "host/chrome.json",
    "host/firefox.json",
    "host/edge.json",
    "host/brave.json",
    "host/host.bat",
    "dist/clipper.xpi",
    "host/server.log",
    "host/jobs.log",
    "host/clipper.log",
    "host/firefox-startup.log",
    "host/last_folder.txt",
    "host/server.pid",
    "host/job.json",
    "host/history.json",
    "host/install-ok.txt",
)
RUNTIME_GLOBS = (
    "host/job-*.json",
    "host/ff-*",
    "**/__pycache__",
    "*.egg-info",
)


@dataclass
class Action:
    kind: str
    target: str
    detail: str = ""


@dataclass
class Plan:
    actions: list[Action] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def add(self, kind: str, target: Path | str, detail: str = "") -> None:
        self.actions.append(Action(kind, str(target), detail))


def is_windows() -> bool:
    return os.name == "nt"


def is_macos() -> bool:
    return sys.platform == "darwin"


def clipper_data_dir() -> Path:
    return tool_snapshot.clipper_data_dir()


def legacy_clipper_home() -> Path:
    return Path.home() / ".clipper"


def extra_tools_dir() -> Path:
    override = os.environ.get("CLIPPER_USER_TOOLS", "").strip()
    if override:
        return Path(override)
    if is_windows() or os.environ.get("LOCALAPPDATA", "").strip():
        return clipper_data_dir() / "tools"
    return Path.home() / ".clipper" / "tools"


def installed_app_dirs() -> list[Path]:
    found: list[Path] = []
    if not is_windows():
        return found
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(key, "").strip()
        if not base:
            continue
        path = Path(base) / "Clipper"
        if path.is_dir() and (path / "server.py").is_file():
            found.append(path)
    return found


def looks_like_clipper(path: Path) -> bool:
    return (path / "server.py").is_file() and (path / "extension" / "manifest.json").is_file()


def source_roots() -> list[Path]:
    roots: list[Path] = []
    if looks_like_clipper(ROOT):
        roots.append(ROOT)
    for path in installed_app_dirs():
        if path not in roots:
            roots.append(path)
    return roots


def firefox_install_dirs() -> list[Path]:
    found: list[Path] = []
    found.extend(find_browser.firefox_install_dirs())
    if is_windows():
        bases = []
        for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            value = os.environ.get(key, "").strip()
            if value:
                bases.append(Path(value))
        local_programs = Path(os.environ.get("LOCALAPPDATA") or "") / "Mozilla Firefox"
        if local_programs.is_dir():
            found.append(local_programs)
        for base in bases:
            if not base.is_dir():
                continue
            for child in base.iterdir():
                name = child.name.lower()
                if child.is_dir() and ("firefox" in name or name == "mozilla firefox"):
                    found.append(child)
                mozilla = child if name == "mozilla" else None
                if mozilla and mozilla.is_dir():
                    for nested in mozilla.iterdir():
                        if nested.is_dir() and "firefox" in nested.name.lower():
                            found.append(nested)
    elif is_macos():
        for path in (
            Path("/Applications/Firefox.app"),
            Path.home() / "Applications" / "Firefox.app",
        ):
            if path.exists():
                found.append(path)
    unique: list[Path] = []
    for path in found:
        resolved = path.resolve() if path.exists() else path
        if resolved not in unique:
            unique.append(resolved)
    return unique


def firefox_hook_files() -> list[Path]:
    files: list[Path] = []
    for install in firefox_install_dirs():
        candidates = [
            install / "clipper.cfg",
            install / "defaults" / "pref" / "clipper-autoconfig.js",
        ]
        if install.suffix == ".app":
            resources = install / "Contents" / "Resources"
            candidates.extend(
                [
                    resources / "clipper.cfg",
                    resources / "defaults" / "pref" / "clipper-autoconfig.js",
                ]
            )
        for path in candidates:
            if path.is_file() and is_clipper_firefox_file(path):
                files.append(path)
    temp = Path(tempfile.gettempdir()) / "clipper-firefox.log"
    if temp.is_file():
        files.append(temp)
    return files


def is_clipper_firefox_file(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    lowered = text.lower()
    if path.name == "clipper-autoconfig.js":
        return "clipper.cfg" in lowered
    if path.name == "clipper.cfg":
        return "clipper" in lowered or ADDON_ID in lowered
    return "clipper" in lowered


def native_manifest_dirs() -> list[Path]:
    home = Path.home()
    if is_windows():
        return []
    if is_macos():
        support = home / "Library" / "Application Support"
        return [
            support / "Mozilla" / "NativeMessagingHosts",
            support / "Google" / "Chrome" / "NativeMessagingHosts",
            support / "Chromium" / "NativeMessagingHosts",
            support / "Microsoft Edge" / "NativeMessagingHosts",
        ]
    config = Path(os.environ.get("XDG_CONFIG_HOME") or (home / ".config"))
    return [
        home / ".mozilla" / "native-messaging-hosts",
        config / "google-chrome" / "NativeMessagingHosts",
        config / "chromium" / "NativeMessagingHosts",
        config / "microsoft-edge" / "NativeMessagingHosts",
    ]


def native_manifest_files(roots: list[Path]) -> list[Path]:
    files: list[Path] = []
    names = (f"{HOST_NAME}.json", "firefox.json", "chrome.json")
    for folder in native_manifest_dirs():
        for name in names:
            path = folder / name
            if path.is_file() and manifest_belongs_to_clipper(path, roots):
                files.append(path)
    for root in roots:
        if root == ROOT:
            continue
        for name in ("firefox.json", "chrome.json"):
            path = root / "host" / name
            if path.is_file() and path not in files:
                files.append(path)
    return files


def manifest_belongs_to_clipper(path: Path, roots: list[Path]) -> bool:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return path.name == f"{HOST_NAME}.json"
    if str(payload.get("name") or "") == HOST_NAME:
        return True
    host_path = str(payload.get("path") or "").lower()
    return any(str(root).lower() in host_path for root in roots)


def registry_keys() -> list[str]:
    if not is_windows():
        return []
    return [
        r"HKCU\Software\Mozilla\NativeMessagingHosts\com.clipper.host",
        r"HKCU\Software\Google\Chrome\NativeMessagingHosts\com.clipper.host",
        r"HKCU\Software\Microsoft\Edge\NativeMessagingHosts\com.clipper.host",
        r"HKCU\Software\Chromium\NativeMessagingHosts\com.clipper.host",
    ]


def shortcut_files() -> list[Path]:
    files: list[Path] = []
    home = Path.home()
    candidates = [
        home / "Desktop" / "Clipper.lnk",
        home / "Desktop" / "Clipper",
        home / "OneDrive" / "Desktop" / "Clipper.lnk",
    ]
    public = os.environ.get("PUBLIC", "").strip()
    if public:
        candidates.append(Path(public) / "Desktop" / "Clipper.lnk")
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        start = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        candidates.extend(
            [
                start / "Clipper.lnk",
                start / "Clipper" / "Clipper.lnk",
            ]
        )
    program_data = os.environ.get("PROGRAMDATA", "").strip()
    if program_data:
        start = Path(program_data) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        candidates.extend(
            [
                start / "Clipper.lnk",
                start / "Clipper" / "Clipper.lnk",
            ]
        )
    for path in candidates:
        if path.exists():
            files.append(path)
    return files


def active_venv(root: Path) -> Path | None:
    prefix = Path(sys.prefix).resolve()
    for name in (".venv", "venv"):
        candidate = (root / name).resolve()
        if candidate.exists() and (prefix == candidate or candidate in prefix.parents):
            return root / name
    return None


def inside_generated_tree(path: Path, root: Path) -> bool:
    try:
        relative = path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    parts = relative.parts
    if not parts:
        return False
    if parts[0] in {".venv", "venv", "tools", "dist", "hidden-bin", "_work"}:
        return True
    if len(parts) >= 2 and parts[0] == "ui" and parts[1] in {"node_modules", "dist"}:
        return True
    return bool(len(parts) >= 2 and parts[0] == "installer" and parts[1] == "cache")


def generated_paths(root: Path) -> list[Path]:
    paths: list[Path] = []
    skip = active_venv(root)
    for relative in GENERATED_DIRS:
        path = root / relative
        if skip is not None and path == skip:
            continue
        if path.exists():
            paths.append(path)
    for relative in GENERATED_FILES:
        path = root / relative
        if path.is_file():
            paths.append(path)
    for pattern in RUNTIME_GLOBS:
        for path in root.glob(pattern):
            if path.exists() and not inside_generated_tree(path, root):
                paths.append(path)
    egg = root / "clipper_yt_video_extractor.egg-info"
    if egg.exists():
        paths.append(egg)
    unique: list[Path] = []
    for path in paths:
        if path not in unique:
            unique.append(path)
    return unique


def in_repo_clips(root: Path) -> list[Path]:
    clips = root / "clips"
    if not clips.is_dir():
        return []
    found: list[Path] = []
    for child in clips.iterdir():
        if child.name == ".gitkeep":
            continue
        found.append(child)
    return found


def path_is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def inno_uninstaller(app_dir: Path) -> Path | None:
    for name in ("unins000.exe", "unins001.exe"):
        path = app_dir / name
        if path.is_file():
            return path
    matches = sorted(app_dir.glob("unins*.exe"))
    return matches[0] if matches else None


def process_rows() -> list[tuple[int, str]]:
    rows: list[tuple[int, str]] = []
    if is_windows():
        script = (
            "Get-CimInstance Win32_Process | "
            "Select-Object ProcessId, CommandLine | ConvertTo-Json -Compress"
        )
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=12,
                creationflags=NO_WINDOW,
            )
        except (OSError, subprocess.TimeoutExpired):
            return rows
        raw = (result.stdout or "").strip()
        if not raw:
            return rows
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return rows
        if isinstance(data, dict):
            data = [data]
        for item in data:
            try:
                pid = int(item.get("ProcessId") or 0)
            except (TypeError, ValueError):
                continue
            rows.append((pid, str(item.get("CommandLine") or "")))
        return rows
    try:
        result = subprocess.run(
            ["ps", "-ax", "-o", "pid=,command="],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
        )
    except (OSError, subprocess.TimeoutExpired):
        return rows
    for line in (result.stdout or "").splitlines():
        text = line.strip()
        if not text:
            continue
        pid_text, _, command = text.partition(" ")
        try:
            pid = int(pid_text)
        except ValueError:
            continue
        rows.append((pid, command))
    return rows


def clipper_pids(roots: list[Path]) -> list[int]:
    markers = [str(root).lower() for root in roots]
    self_pid = os.getpid()
    parent = os.getppid()
    pids: list[int] = []
    needles = (
        "agent.py",
        "server.py",
        "host.py",
        "clipper-host",
        "hidden-run",
        "open clipper.bat",
        "yt-dlp",
        "yt_dlp",
        "ffmpeg",
        "\\_work\\",
        "/_work/",
        "\\tools\\",
        "/tools/",
    )
    for pid, command in process_rows():
        if pid <= 0 or pid in {self_pid, parent}:
            continue
        lowered = command.lower()
        if not any(marker in lowered for marker in markers):
            continue
        if any(needle in lowered for needle in needles):
            pids.append(pid)
    return pids


def firefox_running() -> bool:
    names = ("firefox", "firefox.exe")
    for _pid, command in process_rows():
        lowered = command.lower()
        if any(name in lowered for name in names):
            return True
    return False


def registry_key_exists(key: str) -> bool:
    if not is_windows():
        return False
    try:
        result = subprocess.run(
            ["reg", "query", key],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def installed_packages() -> list[str]:
    found: list[str] = []
    for name in PIP_PACKAGES:
        if tool_snapshot.pip_package_present(name):
            found.append(name)
    return found


def flag_name(tool: str) -> str:
    return tool.replace("-", "_")


def wants_keep(args: argparse.Namespace, tool: str) -> bool:
    return bool(getattr(args, f"keep_{flag_name(tool)}", False))


def wants_remove(args: argparse.Namespace, tool: str) -> bool:
    return bool(getattr(args, f"remove_{flag_name(tool)}", False))


def should_remove_shared_tool(
    tool: str,
    args: argparse.Namespace,
    snapshot: dict | None,
) -> bool:
    if args.keep_packages and tool in {"yt-dlp", "pywebview"}:
        return False
    if wants_keep(args, tool):
        return False
    if wants_remove(args, tool):
        return True
    if tool in PROTECTED_TOOLS:
        return False
    was_present = tool_snapshot.tool_was_present(snapshot, tool)
    if was_present is None:
        return False
    return not was_present


def current_tool_present(tool: str) -> bool:
    detected = tool_snapshot.detect_tools()
    entry = detected.get(tool) or {}
    return bool(entry.get("present"))


def shared_tool_notes(args: argparse.Namespace, snapshot: dict | None) -> list[str]:
    notes: list[str] = []
    if snapshot is None:
        notes.append(
            "No install snapshot was found, so shared tools stay unless a --remove flag is set."
        )
    kept: list[str] = []
    for tool in SHARED_TOOLS:
        if should_remove_shared_tool(tool, args, snapshot):
            continue
        if current_tool_present(tool) or tool in PROTECTED_TOOLS:
            kept.append(tool)
    if kept:
        notes.append("Shared tools left in place: " + ", ".join(kept) + ".")
    notes.append("Clips saved outside the Clipper folder are left alone.")
    notes.append("Quit Firefox completely after this finishes so the add-on unloads.")
    return notes


def collect_plan(args: argparse.Namespace) -> Plan:
    plan = Plan()
    roots = source_roots()
    if args.from_setup:
        roots = [ROOT] if looks_like_clipper(ROOT) else roots
    snapshot = tool_snapshot.read_snapshot()

    for pid in clipper_pids(roots):
        plan.add("stop", str(pid), "Clipper process")

    for path in firefox_hook_files():
        plan.add("remove", path, "Firefox startup hook")

    for path in native_manifest_files(roots):
        plan.add("remove", path, "Native messaging manifest")

    for key in registry_keys():
        if registry_key_exists(key):
            plan.add("registry", key, "Native messaging registration")

    for path in shortcut_files():
        plan.add("remove", path, "Shortcut")

    data_dir = clipper_data_dir()
    if data_dir.exists():
        plan.add("remove", data_dir, "Clipper app data")
    tools_dir = extra_tools_dir()
    if tools_dir.exists() and tools_dir != data_dir / "tools":
        plan.add("remove", tools_dir, "Updated Clipper tools")
    unix_tools = legacy_clipper_home()
    if unix_tools.exists() and not is_windows():
        plan.add("remove", unix_tools, "Clipper user folder")

    if "clipper-yt-video-extractor" in installed_packages():
        plan.add("pip", "clipper-yt-video-extractor", "Python package")

    for tool in SHARED_TOOLS:
        if not should_remove_shared_tool(tool, args, snapshot):
            continue
        if tool in {"yt-dlp", "pywebview"} and tool in installed_packages():
            plan.add("pip", tool, "Python package")
        if current_tool_present(tool) or tool in {"yt-dlp", "pywebview"}:
            plan.add("shared", tool, "Shared tool")

    if not args.from_setup:
        for app_dir in installed_app_dirs():
            uninstaller = inno_uninstaller(app_dir)
            if uninstaller:
                plan.add("inno", uninstaller, "Installed Clipper copy")
            elif app_dir != ROOT:
                plan.add("remove", app_dir, "Installed Clipper copy")

        for root in roots:
            if root in installed_app_dirs() and inno_uninstaller(root):
                continue
            for path in in_repo_clips(root):
                if path_is_inside(path, root):
                    plan.add("remove", path, "Clip saved in the repo")
            if args.keep_repo or root != ROOT:
                for path in generated_paths(root):
                    plan.add("remove", path, "Generated file")
            elif looks_like_clipper(root):
                plan.add("remove-repo", root, "Clipper checkout")

    if firefox_running():
        plan.notes.append("Firefox is open. Quit it after uninstalling so the add-on goes away.")
    plan.notes.extend(shared_tool_notes(args, snapshot))
    if args.keep_repo:
        plan.notes.append("The source checkout was kept because --keep-repo was set.")
        active = active_venv(ROOT)
        if active is not None:
            plan.notes.append(f"The virtualenv currently running this uninstaller was kept: {active}")
    return plan


def print_plan(plan: Plan, dry_run: bool) -> None:
    heading = "Clipper would remove:" if dry_run else "Clipper will remove:"
    print(heading)
    if not plan.actions:
        print("  Nothing Clipper-specific was found.")
    for action in plan.actions:
        label = action.detail or action.kind
        print(f"  {label}: {action.target}")
    if plan.notes:
        print()
        for note in plan.notes:
            print(note)


def confirm(args: argparse.Namespace) -> bool:
    if args.yes or args.dry_run:
        return True
    if not sys.stdin.isatty():
        print("Re-run with --yes to uninstall without a prompt.")
        return False
    prompt = "Uninstall Clipper and delete this folder? [y/N] "
    if args.keep_repo:
        prompt = "Uninstall Clipper from this computer? [y/N] "
    answer = input(prompt).strip().lower()
    return answer in {"y", "yes"}


def stop_pid(pid: int) -> None:
    if pid <= 0:
        return
    if is_windows():
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                timeout=8,
                creationflags=NO_WINDOW,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        return
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return
    deadline = time.time() + 2
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
        except OSError:
            return
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


def remove_path(path: Path) -> None:
    if not path.exists():
        return
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
        return
    path.unlink()


def remove_firefox_file(path: Path) -> None:
    try:
        remove_path(path)
        return
    except OSError as error:
        if not is_windows():
            raise
        print(f"Need permission to remove {path}: {error}")
    elevate_firefox_cleanup()
    if path.exists():
        raise PermissionError(f"Could not remove {path}. Re-run as administrator.")


def elevate_firefox_cleanup() -> None:
    script = Path(__file__).resolve()
    command = [
        "powershell",
        "-NoProfile",
        "-Command",
        (
            "Start-Process -FilePath "
            f"'{sys.executable}' -Verb RunAs -Wait -ArgumentList "
            f"'-3','\"{script}\"','--yes','--firefox-only'"
        ),
    ]
    if Path(sys.executable).name.lower() not in {"py.exe", "py"}:
        command = [
            "powershell",
            "-NoProfile",
            "-Command",
            (
                "Start-Process -FilePath "
                f"'{sys.executable}' -Verb RunAs -Wait -ArgumentList "
                f"'\"{script}\"','--yes','--firefox-only'"
            ),
        ]
    try:
        subprocess.run(command, timeout=120, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"Could not ask for permission to update Firefox: {error}")


def delete_registry_key(key: str) -> None:
    subprocess.run(
        ["reg", "delete", key, "/f"],
        capture_output=True,
        timeout=8,
        creationflags=NO_WINDOW,
    )


def uninstall_package(name: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "pip", "uninstall", "-y", name],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        creationflags=NO_WINDOW,
    )


def run_command(command: list[str], timeout: int = 180) -> bool:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def remove_shared_tool(tool: str) -> None:
    if tool in {"yt-dlp", "pywebview"}:
        uninstall_package(tool)
    if is_windows() and shutil.which("winget"):
        for package_id in WINGET_IDS.get(tool, ()):
            if run_command(
                [
                    "winget",
                    "uninstall",
                    "--id",
                    package_id,
                    "-e",
                    "--accept-source-agreements",
                    "--disable-interactivity",
                ]
            ):
                return
    if is_macos() and shutil.which("brew"):
        brew_name = BREW_NAMES.get(tool) or ""
        if brew_name:
            run_command(["brew", "uninstall", "--ignore-dependencies", brew_name])
            return
    if current_tool_present(tool) and tool not in {"yt-dlp", "pywebview"}:
        print(
            f"Could not find a package-manager uninstall for {tool}. "
            "Remove it yourself if Clipper was the reason it was installed."
        )


def run_inno_uninstaller(path: Path) -> None:
    subprocess.run(
        [str(path), "/VERYSILENT", "/NORESTART"],
        timeout=180,
        creationflags=NO_WINDOW,
    )


def remove_repo(root: Path) -> None:
    os.chdir(tempfile.gettempdir())
    shutil.rmtree(root)


def execute(plan: Plan) -> int:
    failures = 0
    repo_target: Path | None = None
    for action in plan.actions:
        try:
            if action.kind == "stop":
                stop_pid(int(action.target))
            elif action.kind == "remove":
                path = Path(action.target)
                if path.name in FIREFOX_MARKERS or path.name == "clipper-firefox.log":
                    remove_firefox_file(path)
                else:
                    remove_path(path)
            elif action.kind == "registry":
                delete_registry_key(action.target)
            elif action.kind == "pip":
                uninstall_package(action.target)
            elif action.kind == "shared":
                remove_shared_tool(action.target)
            elif action.kind == "inno":
                run_inno_uninstaller(Path(action.target))
            elif action.kind == "remove-repo":
                repo_target = Path(action.target)
            else:
                print(f"Skipped unknown step {action.kind}: {action.target}")
        except Exception as error:  # noqa: BLE001 - uninstall should keep going
            failures += 1
            print(f"Could not {action.kind} {action.target}: {error}")
    if repo_target is not None:
        try:
            remove_repo(repo_target)
        except Exception as error:  # noqa: BLE001
            failures += 1
            print(f"Could not remove {repo_target}: {error}")
    snapshot = tool_snapshot.snapshot_path()
    if snapshot.is_file() and repo_target is not None:
        try:
            snapshot.unlink()
        except OSError:
            pass
    return 1 if failures else 0


def add_shared_flags(parser: argparse.ArgumentParser) -> None:
    for tool in SHARED_TOOLS:
        flag = tool
        aliases_keep = [f"--keep-{flag}"]
        aliases_remove = [f"--remove-{flag}"]
        if tool == "yt-dlp":
            aliases_keep.append("--keep-ytdlp")
            aliases_remove.append("--remove-ytdlp")
        parser.add_argument(
            *aliases_keep,
            action="store_true",
            dest=f"keep_{flag_name(tool)}",
            help=f"Leave {tool} installed.",
        )
        parser.add_argument(
            *aliases_remove,
            action="store_true",
            dest=f"remove_{flag_name(tool)}",
            help=f"Remove {tool} even if it was already installed.",
        )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Uninstall Clipper from this computer.")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be removed.")
    parser.add_argument("--yes", action="store_true", help="Uninstall without asking.")
    parser.add_argument(
        "--keep-packages",
        action="store_true",
        help="Leave Clipper's Python packages installed.",
    )
    parser.add_argument(
        "--keep-repo",
        action="store_true",
        help="Leave this Clipper checkout in place.",
    )
    parser.add_argument("--root", default="", help=argparse.SUPPRESS)
    parser.add_argument("--from-temp", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--from-setup",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--firefox-only",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    add_shared_flags(parser)
    return parser.parse_args(argv)


def firefox_only() -> int:
    failures = 0
    for path in firefox_hook_files():
        try:
            remove_path(path)
            print(f"Removed {path}")
        except OSError as error:
            failures += 1
            print(f"Could not remove {path}: {error}")
    return 1 if failures else 0


def python_outside_repo(root: Path) -> str:
    candidates = [
        Path(sys.base_prefix) / ("python.exe" if is_windows() else "bin/python3"),
        Path(sys.executable),
    ]
    which_python = shutil.which("py") or shutil.which("python3") or shutil.which("python")
    if which_python:
        candidates.append(Path(which_python))
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved.is_file() and not path_is_inside(resolved, root):
            return str(resolved)
    return sys.executable


def relaunch_from_temp(args: argparse.Namespace) -> int:
    temp_dir = Path(tempfile.mkdtemp(prefix="clipper-uninstall-"))
    script = temp_dir / "uninstall.py"
    snapshot_module = temp_dir / "tool_snapshot.py"
    shutil.copy2(Path(__file__).resolve(), script)
    shutil.copy2(SCRIPTS / "tool_snapshot.py", snapshot_module)
    command = [
        python_outside_repo(ROOT),
        str(script),
        "--from-temp",
        "--root",
        str(ROOT),
        "--yes",
    ]
    if args.keep_repo:
        command.append("--keep-repo")
    if args.keep_packages:
        command.append("--keep-packages")
    if args.from_setup:
        command.append("--from-setup")
    for tool in SHARED_TOOLS:
        if wants_keep(args, tool):
            command.append(f"--keep-{tool}")
        if wants_remove(args, tool):
            command.append(f"--remove-{tool}")
    result = subprocess.run(command, timeout=600)
    shutil.rmtree(temp_dir, ignore_errors=True)
    return result.returncode


def apply_root_override(args: argparse.Namespace) -> None:
    global ROOT
    if args.root:
        ROOT = Path(args.root).resolve()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    apply_root_override(args)
    if args.firefox_only:
        return firefox_only()
    if (
        not args.dry_run
        and not args.from_temp
        and not args.keep_repo
        and not args.from_setup
        and looks_like_clipper(ROOT)
        and path_is_inside(Path(__file__).resolve(), ROOT)
    ):
        plan = collect_plan(args)
        print_plan(plan, False)
        if not confirm(args):
            print("Uninstall cancelled.")
            return 1
        return relaunch_from_temp(args)
    plan = collect_plan(args)
    print_plan(plan, args.dry_run)
    if args.dry_run:
        return 0
    if not confirm(args):
        print("Uninstall cancelled.")
        return 1
    status = execute(plan)
    if status == 0:
        print("Clipper is uninstalled.")
    else:
        print("Clipper uninstall finished with some leftovers.")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
