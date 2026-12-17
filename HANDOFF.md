# Agent handoff — `feat/native-direct-save`

Read this before changing anything. Stay on this branch. Do **not** merge to `main` or push unless the user asks. Do **not** invent features. Commit only when asked. Stay local (no remote clip APIs).

Repo: `C:\Users\Or\Downloads\clipper yt video extractor`  
Remote: `https://github.com/orbutbul/clipper-yt-video-extractor.git`  
Default branch is **`main`**, not `master`.  
User: Windows (Or), privately loaded Firefox MV3 add-on `clipper@localhost`.

## What this branch is for

`main` still starts a long-lived Python HTTP server on `127.0.0.1:8765`. The user asked why a server is needed at all: the add-on should send URL / in / out / format / folder to a local script.

This branch replaces that path:

**Firefox popup → `background.js` `sendNativeMessage("com.clipper.host")` → `clipper-host.exe` → one-shot `host/host.py`.**

Save starts a **detached** `pythonw server.py --job job-{id}.json`. Progress is a file `host/job.json`, not HTTP polling. Refresh / Off `taskkill` yt-dlp / ffmpeg. Firefox close still tries native `off`. Popup close must **not** kill the download.

`host.py` is **not** always running. Each native message starts it; it handles one JSON message and exits. `job.json` is only a status file.

HTTP `server.py` / `index.html` can still run if someone uses the web UI; the add-on on this branch must not depend on `:8765`.

## Git state (as of 2026-12-17)

| Ref | Tip | Notes |
| --- | --- | --- |
| `feat/native-direct-save` | `9457482` feat: save clips through the native helper, not a local HTTP server | **plus uncommitted work below** |
| `main` | `2415d41` (10 ahead of `origin/main`, not pushed) | Auto HLS rule, logging stripped. Do not land native-direct-save here unless asked. |

Native-direct-save was implemented on `main` by mistake, then moved to this branch and `main` restored.

### Uncommitted (must keep — this is the latest behavior)

Not in `9457482`. Working tree:

- `host/host.py` — visible folder picker via detached `host/pick_folder.py`; `reveal` opens Explorer
- `host/pick_folder.py` — **untracked**, required
- `extension/background.js` — `status` is instant `{ok:true}` (green helper dot without native ping); `reveal`; browse/reveal skip the native serial queue
- `extension/popup.js` — recent-save path opens Explorer; YouTube tab detect + inject content scripts
- `extension/clip-logic.js` — `youtu.be` / `/live/` / `/embed/` / `isYouTubeUrl`
- `extension/content.js` — `__clipperContent` guard against double inject
- `extension/manifest.json` — `scripting`; Music + `youtu.be` matches
- `tests/test_host.py`, `tests/test_extension.py`

Leave untracked bench files alone unless asked:

- `scripts/bench_download_methods.py`
- `scripts/_bench_out/`

## How Save / Browse / status actually work

1. Popup `runtime.sendMessage` → background.
2. Background `nativeHost(action)` → `com.clipper.host`.
3. `host-launcher.cs` starts `python -u host.py` with stdin/stdout native framing. `WaitForExit(300000)` (5 min) so Browse can wait. **On disk, `clipper-host.exe` may still be an older 10s build** if rebuild failed (exe locked by Firefox). Source is 300000ms.
4. Actions: `ping` / `status` / `on`, `save`, `job`, `exists`, `browse`, `reveal`, `off`, `refresh`.
5. Save: `start_job` writes `host/job-{id}.json` and `Popen` `[pythonw, server.py, --job, that file]`.
6. Popup polls `job` through native every ~400ms while `jobId` is owned.

**Helper light:** green means the add-on loaded, not “HTTP up” and not “native ping succeeded.” `On` still pings. `Refresh` / `Off` still native-kill downloads.

**Browse stall (fixed in working tree, verify):** Tk / FolderBrowserDialog inside the hidden native host never appears; it only showed when the add-on was Reload/Remove’d (process killed). Picker must be a **breakaway** `pythonw host/pick_folder.py` **without** `CREATE_NO_WINDOW`. Do not call `server.py --browse` from the host.

**Open files without a server:** recent-save destination → native `reveal` → `explorer /select,<file>`.

**YouTube not recognized (fixed in working tree, verify):** temporary add-on does not inject into an already-open watch tab. Popup now `scripting.executeScript` `clip-logic.js` + `content.js` if `tabs.sendMessage` fails. After manifest permission changes the user must Reload the add-on **and refresh the YouTube tab**.

## Formats and Auto download (from `main`, still in effect)

Only **yt-dlp-native mp4 merge**. Accurate ffmpeg I/O cuts. Extra formats were added then removed.

**Auto:** native full DASH if video ≤10 min **or** clip >45s **or** clip >8% of duration; else HLS `-S proto:m3u8` + `--download-sections`, fallback native. **Never** auto DASH+ffmpeg-sections (bench: 2 min HLS ~10–18s vs DASH sections 80–97s; 15 min DASH 3s clip ~891s then cut fail). Native fragments 1080 `avc1`.

## What the user must do after extension / host.py changes

1. `about:debugging` → Clipper → **Reload**.
2. **Refresh the YouTube video tab** (content script + new `scripting` permission).
3. Rebuild `clipper-host.exe` only if `host-launcher.cs` changed: `.\scripts\build-native-host.ps1`. If CS0016 “file in use”, close Firefox or unload the add-on first. `host.py` / `pick_folder.py` changes do **not** need a new exe.

Native host registration: HKCU `NativeMessagingHosts\com.clipper.host` → `host/firefox.json` → `host/clipper-host.exe`.

## Tests

```powershell
python -m pytest tests/test_host.py tests/test_extension.py -q
```

`tests/test_api.py::test_shutdown_stops_server_process` may fail on this branch (HTTP `/api/shutdown` vs native stop). Do not “fix” HTTP shutdown unless the user wants the web UI path. Live YouTube tests stay optional / networked.

## Pitfalls (do not regress)

- Do not put GUI dialogs in the native-host process (`CREATE_NO_WINDOW` / winexe). Dialogs stay hidden until Firefox kills the host.
- Do not ping native every 2s for the helper light; that queues behind Browse.
- Do not require `:8765` for Save, Browse, progress, or opening files.
- Kill in-progress download on popup **Refresh** and Helper **Off**, and when **all Firefox windows close** — not when the popup closes.
- `nativeQueue` serializes job polls; Browse/Reveal must not wait on a stuck ping.
- Reloading a temporary add-on does not inject into existing YouTube tabs until refresh or `scripting.executeScript`.
- User rules: no force-push, no `--no-verify`, no commit unless asked, no extra markdown unless asked (this file was requested).

## Suggested first checks for the next agent

1. Confirm `git branch` is `feat/native-direct-save` and the uncommitted files above are present (`host/pick_folder.py` especially).
2. Ask the user to Reload add-on + refresh YouTube, then: green helper dot on popup open, video title on a watch page, Browse shows a Windows folder window, recent clip path opens Explorer.
3. If Browse still only appears after Reload/Remove, the picker is still inheriting a hidden window — fix `pick_folder` flags, not the HTTP server.
4. If helper save times out at ~10s, rebuild `clipper-host.exe` after unloading the add-on (`WaitForExit` in source is 300000ms).
