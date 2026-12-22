"""Show a folder picker in its own visible process."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def pick(initial: str) -> str:
    start = Path(initial) if initial else Path.home() / "Downloads"
    if start.is_file() or not start.exists():
        start = start.parent if start.parent.exists() else Path.home() / "Downloads"
    if sys.platform == "darwin":
        start_literal = str(start).replace("\\", "\\\\").replace('"', '\\"')
        script = (
            'POSIX path of (choose folder with prompt "Choose a folder" '
            f'default location POSIX file "{start_literal}")'
        )
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
            )
        except Exception:
            return ""
        if result.returncode == 0:
            return (result.stdout or "").strip().rstrip("/")
        return ""
    if os.name != "nt":
        return ""
    try:
        start_literal = str(start).replace("'", "''")
        script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$d.Description = 'Choose a folder'; "
            "$d.ShowNewFolderButton = $true; "
            f"if (Test-Path -LiteralPath '{start_literal}') {{ $d.SelectedPath = '{start_literal}' }}; "
            "[void][System.Windows.Forms.Application]::EnableVisualStyles(); "
            "if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { "
            "[Console]::Out.Write($d.SelectedPath) }"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
        if result.returncode == 0:
            return (result.stdout or "").strip()
    except Exception:
        pass
    return ""


def main() -> None:
    initial = sys.argv[1] if len(sys.argv) > 1 else ""
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("browse-result.txt")
    dest.write_text(pick(initial), encoding="utf-8")


if __name__ == "__main__":
    main()
