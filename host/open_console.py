"""Open the download script in its own console, outside the native host."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> None:
    python, script, job = sys.argv[1], sys.argv[2], sys.argv[3]
    flags = subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [python, "-u", script, "--job", job, "--console"],
        cwd=str(Path(script).resolve().parent),
        creationflags=flags,
        close_fds=True,
    )


if __name__ == "__main__":
    main()
