# Contributing

Work on a feature branch. Open a pull request against `main`. Keep commits
small and named for the change they introduce (`feat:`, `fix:`, `docs:`,
`chore:`).

## Setup

Windows:

```powershell
py -3 scripts\install.py
py -3 -m pip install -e ".[dev]"
```

macOS:

```bash
python3 scripts/install.py
python3 scripts/install-mac-host.py
python3 -m pip install -e ".[dev]"
```

## Checks

```powershell
py -3 -m py_compile clipper.py runtime.py clipper_paths.py server.py host\host.py host\agent.py scripts\uninstall.py scripts\install.py scripts\tool_snapshot.py scripts\find_browser.py scripts\browser_setup.py scripts\package_standalone.py scripts\package_mac.py scripts\pack-extension.py scripts\write_checksums.py
py -3 -m pytest -q
ruff check .
```

On macOS, use `python3` in place of `py -3`.

Pack the unsigned add-on with `python3 scripts/pack-extension.py`. Rebuild the
Windows native helper with `scripts/build-native-host.ps1`. Package a frozen
download with `Package Clipper.bat`. On macOS, package a frozen folder with
`python3 scripts/package_mac.py`. Write release checksums with
`python3 scripts/write_checksums.py`. Record user-facing changes in
`CHANGELOG.md`.

Do not commit `_work/`, logs, `host/history.json`, `host/firefox.json`, `host/host.bat`,
compiled `*.exe` helpers, or browser profile folders.
