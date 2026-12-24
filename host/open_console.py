"""Open the download in its own console, outside the native host."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import runtime


def main() -> None:
    job = sys.argv[1]
    flags = subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [*runtime.clipper_argv("--job", job, "--console")],
        cwd=str(runtime.install_root()),
        creationflags=flags,
        close_fds=True,
    )


if __name__ == "__main__":
    main()
