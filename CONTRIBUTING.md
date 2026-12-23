# Contributing

Work on a feature branch. Open a pull request against `main`. Keep commits
small and named for the change they introduce (`feat:`, `fix:`, `docs:`,
`chore:`).

## Setup

```powershell
py -3 scripts\install.py
py -3 -m pip install -e ".[dev]"
```

## Checks

```powershell
py -3 -m py_compile server.py clipper_paths.py host\host.py host\agent.py scripts\uninstall.py scripts\install.py scripts\tool_snapshot.py scripts\find_browser.py scripts\browser_setup.py scripts\package_standalone.py
py -3 -m pytest -q
ruff check .
```

Do not commit `_work/`, logs, `host/history.json`, `host/firefox.json`, `host/host.bat`,
compiled `*.exe` helpers, or Firefox profile folders. Rebuild helpers with
`scripts/build-native-host.ps1`.
