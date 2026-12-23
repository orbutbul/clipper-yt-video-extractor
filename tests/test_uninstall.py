import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNINSTALL_PATH = ROOT / "scripts" / "uninstall.py"
INSTALL_PATH = ROOT / "scripts" / "install.py"
SNAPSHOT_PATH = ROOT / "scripts" / "tool_snapshot.py"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_uninstall():
    load_module("tool_snapshot", SNAPSHOT_PATH)
    load_module("find_browser", ROOT / "scripts" / "find_browser.py")
    return load_module("clipper_uninstall", UNINSTALL_PATH)


def write_clipper_tree(root: Path) -> None:
    (root / "extension").mkdir(parents=True)
    (root / "host").mkdir()
    (root / "clips").mkdir()
    (root / "server.py").write_text("print('clipper')\n", encoding="utf-8")
    (root / "extension" / "manifest.json").write_text("{}", encoding="utf-8")
    (root / "README.md").write_text("Clipper\n", encoding="utf-8")
    (root / "clips" / ".gitkeep").write_text("", encoding="utf-8")
    (root / "clips" / "saved.mp4").write_bytes(b"clip")
    (root / "host" / "history.json").write_text("[]\n", encoding="utf-8")
    (root / "host" / "firefox.json").write_text("{}\n", encoding="utf-8")
    (root / "host" / "host.bat").write_text("@echo off\n", encoding="utf-8")
    (root / "tools").mkdir()
    (root / "tools" / "ffmpeg.exe").write_bytes(b"ffmpeg")
    (root / "ui" / "node_modules").mkdir(parents=True)
    (root / "ui" / "node_modules" / "left-pad.js").write_text("module.exports = 1\n", encoding="utf-8")


def isolate_plan(uninstall, tmp_path, monkeypatch, snapshot=None):
    monkeypatch.setattr(uninstall, "ROOT", tmp_path)
    monkeypatch.setattr(uninstall, "source_roots", lambda: [tmp_path])
    monkeypatch.setattr(uninstall, "installed_app_dirs", list)
    monkeypatch.setattr(uninstall, "firefox_hook_files", list)
    monkeypatch.setattr(uninstall, "native_manifest_files", lambda roots: [])
    monkeypatch.setattr(uninstall, "registry_keys", list)
    monkeypatch.setattr(uninstall, "shortcut_files", list)
    monkeypatch.setattr(uninstall, "clipper_data_dir", lambda: tmp_path / "missing-data")
    monkeypatch.setattr(uninstall, "extra_tools_dir", lambda: tmp_path / "missing-tools")
    monkeypatch.setattr(uninstall, "legacy_clipper_home", lambda: tmp_path / "missing-legacy")
    monkeypatch.setattr(uninstall, "clipper_pids", lambda roots: [])
    monkeypatch.setattr(uninstall, "firefox_running", lambda: False)
    monkeypatch.setattr(uninstall, "installed_packages", lambda: ["yt-dlp", "pywebview"])
    monkeypatch.setattr(uninstall.tool_snapshot, "read_snapshot", lambda: snapshot)
    monkeypatch.setattr(
        uninstall,
        "current_tool_present",
        lambda tool: tool in {"yt-dlp", "pywebview", "ffmpeg", "python", "firefox", "node"},
    )
    monkeypatch.setattr(uninstall, "shared_tool_notes", lambda args, snapshot: [])


def test_firefox_hook_files_are_detected_and_other_prefs_are_kept(tmp_path, monkeypatch):
    uninstall = load_uninstall()
    firefox = tmp_path / "Mozilla Firefox"
    pref = firefox / "defaults" / "pref"
    pref.mkdir(parents=True)
    hook = firefox / "clipper.cfg"
    autoconfig = pref / "clipper-autoconfig.js"
    other = pref / "channel-prefs.js"
    hook.write_text('clipperInstall("startup"); clipper@localhost\n', encoding="utf-8")
    autoconfig.write_text('pref("general.config.filename", "clipper.cfg");\n', encoding="utf-8")
    other.write_text('pref("app.update.channel", "release");\n', encoding="utf-8")
    monkeypatch.setattr(uninstall, "firefox_install_dirs", lambda: [firefox])
    monkeypatch.setattr(uninstall.tempfile, "gettempdir", lambda: str(tmp_path / "temp"))

    found = uninstall.firefox_hook_files()

    assert hook in found
    assert autoconfig in found
    assert other not in found


def test_unrelated_firefox_cfg_is_left_alone(tmp_path, monkeypatch):
    uninstall = load_uninstall()
    firefox = tmp_path / "Mozilla Firefox"
    firefox.mkdir()
    other = firefox / "clipper.cfg"
    other.write_text("// company policy\n", encoding="utf-8")
    monkeypatch.setattr(uninstall, "firefox_install_dirs", lambda: [firefox])
    monkeypatch.setattr(uninstall.tempfile, "gettempdir", lambda: str(tmp_path / "temp"))

    assert uninstall.firefox_hook_files() == []


def test_native_manifest_is_removed_only_when_it_belongs_to_clipper(tmp_path):
    uninstall = load_uninstall()
    clipper = tmp_path / "clipper"
    write_clipper_tree(clipper)
    ours = tmp_path / "com.clipper.host.json"
    theirs = tmp_path / "com.other.host.json"
    ours.write_text(
        json.dumps({"name": "com.clipper.host", "path": str(clipper / "host" / "clipper-host")}),
        encoding="utf-8",
    )
    theirs.write_text(json.dumps({"name": "com.other.host", "path": "/opt/other"}), encoding="utf-8")

    assert uninstall.manifest_belongs_to_clipper(ours, [clipper]) is True
    assert uninstall.manifest_belongs_to_clipper(theirs, [clipper]) is False


def test_generated_cleanup_keeps_source_files(tmp_path):
    uninstall = load_uninstall()
    write_clipper_tree(tmp_path)

    generated = uninstall.generated_paths(tmp_path)

    assert tmp_path / "tools" in generated
    assert tmp_path / "ui" / "node_modules" in generated
    assert tmp_path / "host" / "history.json" in generated
    assert tmp_path / "server.py" not in generated
    assert tmp_path / "README.md" not in generated
    assert tmp_path / "host" / "firefox.json" in generated
    assert tmp_path / "host" / "host.bat" in generated
    assert tmp_path / "clips" / "saved.mp4" not in generated


def test_active_virtualenv_is_kept_when_repo_stays(tmp_path, monkeypatch):
    uninstall = load_uninstall()
    write_clipper_tree(tmp_path)
    venv = tmp_path / ".venv"
    nested = venv / "lib" / "__pycache__"
    nested.mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = .\n", encoding="utf-8")
    monkeypatch.setattr(uninstall.sys, "prefix", str(venv))

    generated = uninstall.generated_paths(tmp_path)

    assert venv not in generated
    assert nested not in generated
    assert tmp_path / "tools" in generated


def test_default_plan_deletes_repo_and_in_repo_clips_only(tmp_path, monkeypatch, capsys):
    uninstall = load_uninstall()
    write_clipper_tree(tmp_path)
    outside = tmp_path / "Desktop" / "holiday.mp4"
    outside.parent.mkdir()
    outside.write_bytes(b"outside")
    isolate_plan(uninstall, tmp_path, monkeypatch, snapshot=None)

    status = uninstall.main(["--dry-run"])
    output = capsys.readouterr().out

    assert status == 0
    assert str(tmp_path / "clips" / "saved.mp4") in output
    assert str(tmp_path) in output
    assert str(outside) not in output
    assert (tmp_path / "clips" / "saved.mp4").is_file()
    assert outside.is_file()
    assert (tmp_path / "server.py").is_file()


def test_keep_repo_still_deletes_in_repo_clips(tmp_path, monkeypatch):
    uninstall = load_uninstall()
    write_clipper_tree(tmp_path)
    isolate_plan(uninstall, tmp_path, monkeypatch, snapshot=None)

    args = uninstall.parse_args(["--keep-repo"])
    plan = uninstall.collect_plan(args)
    targets = [action.target for action in plan.actions]

    assert str(tmp_path / "clips" / "saved.mp4") in targets
    assert all(action.kind != "remove-repo" for action in plan.actions)


def test_execute_deletes_in_repo_clips_and_leaves_outside_clips(tmp_path):
    uninstall = load_uninstall()
    write_clipper_tree(tmp_path)
    outside = tmp_path / "Movies" / "saved-elsewhere.mp4"
    outside.parent.mkdir()
    outside.write_bytes(b"keep me")
    plan = uninstall.Plan()
    for path in uninstall.in_repo_clips(tmp_path):
        plan.add("remove", path, "Clip saved in the repo")

    assert uninstall.execute(plan) == 0
    assert not (tmp_path / "clips" / "saved.mp4").exists()
    assert outside.is_file()
    assert (tmp_path / "server.py").is_file()


def test_snapshot_keeps_tools_that_were_already_installed(tmp_path, monkeypatch):
    uninstall = load_uninstall()
    write_clipper_tree(tmp_path)
    snapshot = {
        "tools": {
            "ffmpeg": {"present": True},
            "yt-dlp": {"present": True},
            "quickjs": {"present": True},
            "pywebview": {"present": True},
            "python": {"present": True},
            "firefox": {"present": True},
            "node": {"present": True},
        }
    }
    isolate_plan(uninstall, tmp_path, monkeypatch, snapshot=snapshot)

    args = uninstall.parse_args(["--keep-repo"])
    plan = uninstall.collect_plan(args)

    assert all(action.kind not in {"pip", "shared"} or action.target == "clipper-yt-video-extractor" for action in plan.actions)
    assert all(action.target not in {"ffmpeg", "yt-dlp", "pywebview"} for action in plan.actions if action.kind == "shared")


def test_snapshot_removes_tools_that_were_missing_at_install(tmp_path, monkeypatch):
    uninstall = load_uninstall()
    write_clipper_tree(tmp_path)
    snapshot = {
        "tools": {
            "ffmpeg": {"present": False},
            "yt-dlp": {"present": False},
            "quickjs": {"present": False},
            "pywebview": {"present": False},
            "python": {"present": True},
            "firefox": {"present": False},
            "node": {"present": False},
        }
    }
    isolate_plan(uninstall, tmp_path, monkeypatch, snapshot=snapshot)

    args = uninstall.parse_args(["--keep-repo"])
    plan = uninstall.collect_plan(args)
    shared = {action.target for action in plan.actions if action.kind == "shared"}
    packages = {action.target for action in plan.actions if action.kind == "pip"}

    assert "ffmpeg" in shared
    assert "yt-dlp" in shared
    assert "pywebview" in shared
    assert "yt-dlp" in packages
    assert "firefox" not in shared
    assert "node" not in shared
    assert "python" not in shared


def test_remove_and_keep_flags_override_the_snapshot(tmp_path, monkeypatch):
    uninstall = load_uninstall()
    write_clipper_tree(tmp_path)
    snapshot = {
        "tools": {
            "ffmpeg": {"present": True},
            "yt-dlp": {"present": False},
            "quickjs": {"present": True},
            "pywebview": {"present": True},
            "python": {"present": True},
            "firefox": {"present": True},
            "node": {"present": True},
        }
    }
    isolate_plan(uninstall, tmp_path, monkeypatch, snapshot=snapshot)

    args = uninstall.parse_args(["--keep-repo", "--keep-yt-dlp", "--remove-ffmpeg", "--remove-node"])
    plan = uninstall.collect_plan(args)
    shared = {action.target for action in plan.actions if action.kind == "shared"}

    assert "yt-dlp" not in shared
    assert "ffmpeg" in shared
    assert "node" in shared


def test_install_snapshot_is_written_once(tmp_path, monkeypatch):
    snapshot = load_module("tool_snapshot", SNAPSHOT_PATH)
    monkeypatch.setattr(snapshot, "clipper_data_dir", lambda: tmp_path / "Clipper")
    monkeypatch.setattr(
        snapshot,
        "detect_tools",
        lambda: {"ffmpeg": {"present": False, "path": ""}},
    )

    first = snapshot.write_snapshot()
    monkeypatch.setattr(
        snapshot,
        "detect_tools",
        lambda: {"ffmpeg": {"present": True, "path": "ffmpeg"}},
    )
    second = snapshot.write_snapshot()

    assert first == second
    saved = json.loads(first.read_text(encoding="utf-8"))
    assert saved["tools"]["ffmpeg"]["present"] is False
