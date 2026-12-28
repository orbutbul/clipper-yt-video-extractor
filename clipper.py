"""Clipper entry point. One binary opens the window, talks to the browser, or runs a download."""

from __future__ import annotations

import sys
from pathlib import Path

import runtime

ROOT = runtime.install_root()
HOST = ROOT / "host"
SCRIPTS = ROOT / "scripts"
for folder in (SCRIPTS, HOST, ROOT):
    path = str(folder)
    if path not in sys.path:
        sys.path.insert(0, path)


def run_window() -> None:
    import agent

    agent.main()


def run_host() -> None:
    import host

    host.main()


def run_job(argv: list[str]) -> None:
    import server

    if len(argv) < 2:
        raise SystemExit("Clipper --job needs a job file.")
    server.console_output = "--console" in argv
    server.run_job_file(Path(argv[1]))


def run_pick_folder(argv: list[str]) -> None:
    import pick_folder

    sys.argv = ["pick_folder.py", *argv[1:]]
    pick_folder.main()


def run_yt_dlp(argv: list[str]) -> None:
    import yt_dlp

    raise SystemExit(yt_dlp.main(argv[1:]))


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"--window", "window"}:
        run_window()
        return
    mode = args[0]
    if mode == "--host":
        run_host()
        return
    if mode == "--job":
        run_job(args)
        return
    if mode == "--pick-folder":
        run_pick_folder(args)
        return
    if mode == "--yt-dlp":
        run_yt_dlp(args)
        return
    raise SystemExit(
        "Usage: clipper [--window] | --host | --job FILE [--console] | --pick-folder START DEST | --yt-dlp ..."
    )


if __name__ == "__main__":
    main()
