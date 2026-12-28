"""Assemble a Clipper download that includes the program and the extension.

The default build freezes Clipper.exe so the user does not install Python.
Sidecar files stay next to the executable: the window, the extension, and
yt-dlp, ffmpeg, and QuickJS. Pass --portable-only to write the Python folder
instead of the frozen executable.
"""

from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import browser_setup
import write_checksums

DIST = ROOT / "dist"
PORTABLE = DIST / "Clipper"
PORTABLE_ZIP = DIST / "Clipper-portable.zip"
STANDALONE = DIST / "ClipperStandalone"
STANDALONE_ZIP = DIST / "Clipper-standalone.zip"
FROZEN = DIST / "frozen"
WORK = DIST / "pyinstaller-work"
SPEC = DIST / "pyinstaller-spec"

COPY_FILES = [
    "clipper.py",
    "runtime.py",
    "server.py",
    "clipper_paths.py",
    "requirements.txt",
    "pyproject.toml",
    "LICENSE",
    "README.md",
    "CHANGELOG.md",
    "Open Clipper.bat",
    "clipper.ico",
]
COPY_TREES = [
    "extension",
    "ui/dist",
    "tools",
]
HOST_FILES = [
    "agent.py",
    "host.py",
    "pick_folder.py",
    "open_console.py",
]
HOST_LAUNCHERS = [
    "windows/host-launcher.cs",
    "windows/hidden-run.cs",
    "windows/clipper-host.exe",
    "macos/clipper-host",
]
SCRIPT_FILES = [
    "find_browser.py",
    "browser_setup.py",
    "tool_snapshot.py",
    "install.py",
    "uninstall.py",
    "build-native-host.ps1",
    "setup-windows.ps1",
    "pack-extension.py",
]
PACKAGE_DOCS = ("LICENSE", "README.md", "CHANGELOG.md")
STANDALONE_START = """Clipper standalone package

This folder does not need Python, the source checkout, or tools from PATH.

1. Keep this whole folder together.
2. Run Start Clipper.bat or Clipper.exe.
3. Open the gear, click the browser you want, then load the extension folder from this package.
4. Chrome or Edge: turn on Developer mode, choose Load unpacked, and pick the extension folder.
5. Firefox ESR, Developer Edition, or Nightly: install clipper.xpi after setting xpinstall.signatures.required to false.
6. Leave the Clipper window open while you save.

If the popup says Clipper is not running, start Clipper.exe and leave the window open.
If a save fails, read the log in the Clipper window. README.md has the longer install notes.
"""
PORTABLE_START = """Clipper portable package

1. Install Python 3.11+ if this package is not frozen yet.
2. Run Open Clipper.bat on Windows, or python3 clipper.py.
3. Open Clipper settings, click the browser you want, then load the extension folder.
4. Chrome or Edge: turn on Developer mode, choose Load unpacked, and pick the extension folder.
5. Firefox ESR, Developer Edition, or Nightly: install clipper.xpi after setting xpinstall.signatures.required to false.
6. Leave the Clipper window open while you save.

If the popup says Clipper is not running, start Clipper and leave the window open.
"""
SIDECAR_TOOLS = ("yt-dlp.exe", "ffmpeg.exe", "qjs.exe")


def run(command: list[str], cwd: Path | None = None) -> None:
    result = subprocess.run(command, cwd=str(cwd or ROOT), check=False)
    if result.returncode != 0:
        raise SystemExit(f"Command failed: {' '.join(command)}")


def build_ui() -> None:
    ui = ROOT / "ui"
    npm = shutil.which("npm")
    if npm is None:
        if not (ui / "dist" / "index.html").is_file():
            raise SystemExit("npm was not found, and ui/dist is missing. Install Node.js and build the window.")
        print("npm was not found. Using the existing ui/dist build.")
        return
    if not (ui / "node_modules").is_dir():
        run([npm, "install"], cwd=ui)
    run([npm, "run", "build"], cwd=ui)
    if not (ui / "dist" / "index.html").is_file():
        raise SystemExit("The window build did not produce ui/dist/index.html.")


def copy_file(source: Path, dest: Path) -> None:
    if not source.is_file():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, dest)


def copy_tree(source: Path, dest: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, dest, dirs_exist_ok=True)


def copy_package_docs(dest: Path) -> None:
    for name in PACKAGE_DOCS:
        copy_file(ROOT / name, dest / name)


def pack_addon() -> Path:
    spec = importlib.util.spec_from_file_location(
        "clipper_pack_extension",
        SCRIPTS / "pack-extension.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module.pack()


def copy_packed_addon(dest: Path) -> None:
    copy_file(pack_addon(), dest / "clipper.xpi")


def require_tools() -> None:
    missing = [name for name in SIDECAR_TOOLS if not (ROOT / "tools" / name).is_file()]
    if missing:
        raise SystemExit(
            "Standalone Clipper needs private copies of "
            + ", ".join(missing)
            + " in tools/. Run the installer tool download first."
        )


def write_zip(folder: Path, archive_path: Path) -> Path:
    if archive_path.exists():
        archive_path.unlink()
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in folder.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(DIST))
    return archive_path


def assemble_portable() -> Path:
    if PORTABLE.exists():
        shutil.rmtree(PORTABLE)
    PORTABLE.mkdir(parents=True)
    for name in COPY_FILES:
        copy_file(ROOT / name, PORTABLE / name)
    for name in COPY_TREES:
        copy_tree(ROOT / name, PORTABLE / name)
    for name in HOST_FILES:
        copy_file(ROOT / "host" / name, PORTABLE / "host" / name)
    for name in HOST_LAUNCHERS:
        copy_file(ROOT / "host" / name, PORTABLE / "host" / name)
    browser_setup.write_host_bat(host_directory=PORTABLE / "host")
    for name in SCRIPT_FILES:
        copy_file(ROOT / "scripts" / name, PORTABLE / "scripts" / name)
    clips = PORTABLE / "clips"
    clips.mkdir(exist_ok=True)
    (clips / ".gitkeep").write_text("", encoding="utf-8")
    copy_package_docs(PORTABLE)
    copy_packed_addon(PORTABLE)
    (PORTABLE / "START.txt").write_text(PORTABLE_START, encoding="utf-8")
    return PORTABLE


def pyinstaller_base() -> list[str]:
    return [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(FROZEN),
        "--workpath",
        str(WORK),
        "--specpath",
        str(SPEC),
        "--paths",
        str(ROOT),
        "--paths",
        str(ROOT / "host"),
        "--paths",
        str(ROOT / "scripts"),
        "--hidden-import",
        "server",
        "--hidden-import",
        "runtime",
        "--hidden-import",
        "clipper",
        "--hidden-import",
        "clipper_paths",
        "--hidden-import",
        "agent",
        "--hidden-import",
        "host",
        "--hidden-import",
        "pick_folder",
        "--hidden-import",
        "open_console",
        "--hidden-import",
        "yt_dlp",
        "--hidden-import",
        "browser_setup",
        "--hidden-import",
        "find_browser",
        "--hidden-import",
        "tool_snapshot",
    ]


def freeze_executables() -> tuple[Path, Path]:
    try:
        import PyInstaller  # noqa: F401
    except ImportError as error:
        raise SystemExit("PyInstaller is not installed. Run: py -3 -m pip install pyinstaller") from error
    if FROZEN.exists():
        shutil.rmtree(FROZEN)
    icon = ROOT / "clipper.ico"
    windowed = pyinstaller_base() + [
        "--onedir",
        "--windowed",
        "--name",
        "Clipper",
        "--collect-all",
        "webview",
        "--hidden-import",
        "clr",
        "--hidden-import",
        "webview.platforms.winforms",
        "--hidden-import",
        "webview.platforms.edgechromium",
    ]
    if icon.is_file():
        windowed.extend(["--icon", str(icon)])
    windowed.append(str(ROOT / "clipper.py"))
    run(windowed)
    host = pyinstaller_base() + [
        "--onefile",
        "--console",
        "--name",
        "clipper-host",
        str(ROOT / "host" / "host.py"),
    ]
    run(host)
    clipper_dir = FROZEN / "Clipper"
    host_exe = FROZEN / "clipper-host.exe"
    if not (clipper_dir / "Clipper.exe").is_file():
        raise SystemExit("PyInstaller did not write Clipper.exe.")
    if not host_exe.is_file():
        raise SystemExit("PyInstaller did not write clipper-host.exe.")
    return clipper_dir, host_exe


def assemble_standalone() -> Path:
    require_tools()
    clipper_dir, host_exe = freeze_executables()
    if STANDALONE.exists():
        shutil.rmtree(STANDALONE)
    shutil.copytree(clipper_dir, STANDALONE)
    copy_file(host_exe, STANDALONE / "clipper-host.exe")
    copy_file(ROOT / "clipper.py", STANDALONE / "clipper.py")
    copy_file(ROOT / "runtime.py", STANDALONE / "runtime.py")
    copy_file(ROOT / "server.py", STANDALONE / "server.py")
    copy_file(ROOT / "clipper_paths.py", STANDALONE / "clipper_paths.py")
    copy_file(ROOT / "clipper.ico", STANDALONE / "clipper.ico")
    copy_package_docs(STANDALONE)
    copy_tree(ROOT / "extension", STANDALONE / "extension")
    copy_packed_addon(STANDALONE)
    copy_tree(ROOT / "ui" / "dist", STANDALONE / "ui" / "dist")
    tools = STANDALONE / "tools"
    tools.mkdir(exist_ok=True)
    for name in SIDECAR_TOOLS:
        copy_file(ROOT / "tools" / name, tools / name)
    for name in HOST_FILES:
        copy_file(ROOT / "host" / name, STANDALONE / "host" / name)
    for name in HOST_LAUNCHERS:
        if name.endswith(".exe"):
            continue
        copy_file(ROOT / "host" / name, STANDALONE / "host" / name)
    browser_setup.write_host_bat(host_directory=STANDALONE / "host")
    for name in SCRIPT_FILES:
        copy_file(ROOT / "scripts" / name, STANDALONE / "scripts" / name)
    (STANDALONE / "clips").mkdir(exist_ok=True)
    (STANDALONE / "host").mkdir(exist_ok=True)
    (STANDALONE / "host" / "history.json").write_text("[]\n", encoding="utf-8")
    (STANDALONE / "Start Clipper.bat").write_text(
        "\r\n".join(
            [
                "@echo off",
                'cd /d "%~dp0"',
                '"%~dp0Clipper.exe"',
                "if errorlevel 1 (",
                "  echo Clipper failed to start.",
                "  pause",
                ")",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (STANDALONE / "START.txt").write_text(STANDALONE_START, encoding="utf-8")
    return STANDALONE


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Package Clipper for a GitHub download.")
    parser.add_argument("--skip-ui", action="store_true", help="Use the existing ui/dist build.")
    parser.add_argument(
        "--portable-only",
        action="store_true",
        help="Write the Python portable folder and skip the frozen executable.",
    )
    parser.add_argument("--freeze", action="store_true", help="Build the frozen executable. This is the default.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.skip_ui:
        build_ui()
    if args.portable_only:
        folder = assemble_portable()
        archive = write_zip(folder, PORTABLE_ZIP)
        checksums = write_checksums.write_checksums()
        print(f"Wrote {folder}")
        print(f"Wrote {archive}")
        print(f"Wrote {checksums}")
        return 0
    folder = assemble_standalone()
    archive = write_zip(folder, STANDALONE_ZIP)
    checksums = write_checksums.write_checksums()
    print(f"Wrote {folder}")
    print(f"Wrote {archive}")
    print(f"Wrote {checksums}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
