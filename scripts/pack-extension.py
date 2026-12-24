"""Pack the unsigned Clipper add-on as dist/clipper.xpi."""

from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "extension"
OUTPUT = ROOT / "dist" / "clipper.xpi"


def pack() -> Path:
    if not (SOURCE / "manifest.json").is_file():
        raise SystemExit("extension/manifest.json is missing.")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    if OUTPUT.exists():
        OUTPUT.unlink()
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(SOURCE.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(SOURCE).as_posix())
    return OUTPUT


def main() -> None:
    path = pack()
    print(f"Packed {path}")


if __name__ == "__main__":
    main()
