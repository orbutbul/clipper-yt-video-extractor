# Contributing

Work on a feature branch. Open a pull request against `main`. Keep commits
small and named for the change they introduce (`feat:`, `fix:`, `docs:`,
`chore:`).

## Setup

```powershell
py -3 -m pip install -r requirements.txt
py -3 -m pip install -e ".[dev]"
```

## Checks

```powershell
py -3 -m py_compile server.py host\host.py host\agent.py
py -3 -m pytest -q
ruff check .
```

Do not commit `_work/`, logs, `host/history.json`, compiled `*.exe` helpers, or Firefox profile
folders. Rebuild helpers with `scripts/build-native-host.ps1`.
