"""Freeze Clipper on this Mac and assemble a runnable folder.

The frozen binary matches the Mac that builds it: Intel here, Apple Silicon on
an M-series Mac. Sidecar files stay next to the executable: the window, the
extension, the browser helper, and ffmpeg.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import write_checksums

DIST = ROOT / "dist"
FROZEN = DIST / "frozen-mac"
WORK = DIST / "pyinstaller-work-mac"
SPEC = DIST / "pyinstaller-spec-mac"
APP = DIST / "ClipperMac"
APP_ZIP = DIST / "ClipperMac.zip"
PACKAGE_DOCS = ("LICENSE", "README.md", "CHANGELOG.md")
MAC_START = """Clipper for Mac

1. Keep this whole folder together.
2. Open Clipper in this folder.
3. Register the browser helper with: python3 scripts/install-mac-host.py
4. Chrome or Edge: turn on Developer mode, choose Load unpacked, and pick the extension folder.
5. Firefox ESR, Developer Edition, or Nightly: install clipper.xpi after setting xpinstall.signatures.required to false.
6. Leave the Clipper window open while you save.

If the popup says Clipper is not running, open Clipper and leave the window open.
If a save fails, read the log in the Clipper window. README.md has the longer install notes.
"""

HOST_FILES = (
    "agent.py",
    "host.py",
    "pick_folder.py",
    "open_console.py",
)
SCRIPT_FILES = (
    "browser_setup.py",
    "find_browser.py",
    "tool_snapshot.py",
    "install-mac-host.py",
    "pack-extension.py",
)


def run(command: list[str], cwd: Path | None = None) -> None:
    result = subprocess.run(command, cwd=str(cwd or ROOT), check=False)
    if result.returncode != 0:
        raise SystemExit(f"Command failed: {' '.join(command)}")


def machine_arch() -> str:
    machine = platform.machine().lower()
    if machine in {"arm64", "aarch64"}:
        return "arm64"
    if machine in {"x86_64", "amd64"}:
        return "x86_64"
    return machine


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


def write_zip(folder: Path, archive_path: Path) -> Path:
    if archive_path.exists():
        archive_path.unlink()
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in folder.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(DIST))
    return archive_path


def ffmpeg_source() -> Path:
    bundled = ROOT / "tools" / "ffmpeg"
    if bundled.is_file():
        return bundled
    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    raise SystemExit("ffmpeg was not found. Install it, or put an ffmpeg binary in tools/ffmpeg.")


def freeze_clipper() -> Path:
    try:
        import PyInstaller  # noqa: F401
    except ImportError as error:
        raise SystemExit("PyInstaller is not installed. Run: python3 -m pip install pyinstaller") from error
    if FROZEN.exists():
        shutil.rmtree(FROZEN)
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        "Clipper",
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
        "clipper_paths",
        "--hidden-import",
        "browser_setup",
        "--hidden-import",
        "find_browser",
        "--hidden-import",
        "tool_snapshot",
        "--hidden-import",
        "agent",
        "--hidden-import",
        "host",
        "--hidden-import",
        "pick_folder",
        "--hidden-import",
        "webview.platforms.cocoa",
        "--collect-all",
        "webview",
        "--collect-all",
        "yt_dlp",
        str(ROOT / "clipper.py"),
    ]
    run(command)
    binary = FROZEN / "Clipper" / "Clipper"
    if not binary.is_file():
        raise SystemExit("PyInstaller did not write Clipper.")
    return FROZEN / "Clipper"


def assemble(frozen_dir: Path) -> Path:
    if APP.exists():
        shutil.rmtree(APP)
    shutil.copytree(frozen_dir, APP)
    (APP / "host" / "macos").mkdir(parents=True, exist_ok=True)
    (APP / "scripts").mkdir(parents=True, exist_ok=True)
    (APP / "tools").mkdir(parents=True, exist_ok=True)
    (APP / "clips").mkdir(parents=True, exist_ok=True)
    for name in HOST_FILES:
        copy_file(ROOT / "host" / name, APP / "host" / name)
    copy_file(ROOT / "host" / "macos" / "clipper-host", APP / "host" / "macos" / "clipper-host")
    for name in SCRIPT_FILES:
        copy_file(ROOT / "scripts" / name, APP / "scripts" / name)
    copy_tree(ROOT / "ui" / "dist", APP / "ui" / "dist")
    copy_tree(ROOT / "extension", APP / "extension")
    copy_file(pack_addon(), APP / "clipper.xpi")
    copy_package_docs(APP)
    copy_file(ROOT / "clipper.ico", APP / "clipper.ico")
    ffmpeg = ffmpeg_source()
    copy_file(ffmpeg, APP / "tools" / "ffmpeg")
    os.chmod(APP / "Clipper", 0o755)
    os.chmod(APP / "host" / "macos" / "clipper-host", 0o755)
    os.chmod(APP / "tools" / "ffmpeg", 0o755)
    (APP / "START.txt").write_text(MAC_START, encoding="utf-8")
    return APP


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Freeze and assemble Clipper for this Mac.")
    parser.add_argument("--skip-ui", action="store_true", help="Use the existing ui/dist build.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if sys.platform != "darwin":
        raise SystemExit("This packager is for macOS.")
    args = parse_args(argv)
    arch = machine_arch()
    print(f"Building a {arch} Clipper app on this Mac.")
    if not args.skip_ui:
        build_ui()
    frozen_dir = freeze_clipper()
    app = assemble(frozen_dir)
    archive = write_zip(app, APP_ZIP)
    checksums = write_checksums.write_checksums()
    print(f"Wrote {app}")
    print(f"Wrote {archive}")
    print(f"Wrote {checksums}")
    print(f"Start it with: {app / 'Clipper'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
