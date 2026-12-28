"""Write SHA-256 checksums for Clipper release files in dist/."""

from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
OUTPUT = DIST / "SHA256SUMS.txt"
RELEASE_FILES = (
    "ClipperSetup.exe",
    "Clipper-standalone.zip",
    "Clipper-portable.zip",
    "ClipperMac.zip",
    "clipper.xpi",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_checksums(dist: Path = DIST, output: Path = OUTPUT) -> Path:
    lines: list[str] = []
    for name in RELEASE_FILES:
        path = dist / name
        if path.is_file():
            lines.append(f"{sha256_file(path)}  {name}")
    if not lines:
        raise SystemExit("No release files were found in dist/.")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output


def main() -> None:
    path = write_checksums()
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
