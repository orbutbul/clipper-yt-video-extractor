import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "write_checksums.py"


def load_checksums():
    spec = importlib.util.spec_from_file_location("clipper_write_checksums", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_write_checksums_hashes_release_files(tmp_path):
    checksums = load_checksums()
    archive = tmp_path / "Clipper-standalone.zip"
    archive.write_bytes(b"clipper-zip")
    (tmp_path / "clipper.xpi").write_bytes(b"clipper-xpi")
    output = tmp_path / "SHA256SUMS.txt"
    checksums.write_checksums(dist=tmp_path, output=output)
    text = output.read_text(encoding="utf-8")
    assert "Clipper-standalone.zip" in text
    assert "clipper.xpi" in text
    assert checksums.sha256_file(archive) in text
