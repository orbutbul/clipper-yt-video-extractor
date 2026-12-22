# Clipper

Mark a start and end while a YouTube video is playing, then save that span as an mp4 or mp3 on this computer. Nothing is sent to a clip service. The browser add-on only delivers the save. A program already running on the machine downloads it and shows what is happening.

## What you get

- A toolbar popup in Firefox, Chrome, or Edge: video title, file name, in and out marks, a folder, and Save
- A desktop window with the clip being saved, a queue, a rough progress bar, a log, and clips you have already saved. The window is shown in WebView2
- Downloads that run in the background. The finished file is written to the project's `clips` folder, then moved to the folder you chose

Press **I** for the start and **O** for the end. If the pointer is over the timeline, that time is used. Otherwise the playhead is used.

## What you need

| Tool | Why |
| --- | --- |
| Windows | The window, the folder picker, and the hidden download are Windows-specific |
| Python 3.11+ | The local program and the download script |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Fetches the YouTube media |
| [ffmpeg](https://ffmpeg.org/) | Cuts the clip |
| QuickJS or Node.js | yt-dlp's YouTube JavaScript runtime |
| Firefox 121+, Chrome, or Edge | The toolbar add-on |

```powershell
.\Install Clipper.bat
```

On macOS:

```bash
python3 scripts/install.py
```

That records which shared tools are already on this computer, then installs Clipper's Python packages.

A source checkout can use ffmpeg and a JavaScript runtime from `PATH`. The Windows installer ships private copies of yt-dlp, ffmpeg, and QuickJS.

## Install on Windows

Rebuild the installer after a Clipper change:

```powershell
.\installer\build.ps1
```

That script builds the window, downloads the pinned tools listed in `installer\tools.json` when they are missing, and writes `dist\ClipperSetup.exe`. Re-run it whenever Clipper changes. After you bump a tool version in `installer\tools.json`, re-run it with `-RefreshTools`.

`dist\ClipperSetup.exe` copies Clipper onto this PC, including the private download tools. It also tells Firefox to load the add-on every time Firefox starts, so it is still there after you close the browser. Quit Firefox completely once after installing, then open it again. Start Clipper from the desktop icon before you save.

Python 3.11 or newer has to be installed first. The installer uses the `py` launcher. The build machine also needs Node.js, because that is what builds the window.

## Load the add-on

The same `extension` folder works in Firefox, Chrome, Edge, and other Chromium browsers. Load that folder, then start Clipper before you save. After a change to the add-on files, reload the add-on in that browser and refresh the YouTube tab.

The add-on talks to Clipper through a native helper named `com.clipper.host`. Loading the add-on is not enough by itself: that helper has to be registered for the browser you are using.

- Windows: `scripts\build-native-host.ps1` registers the helper for Firefox, Chrome, and Edge.
- macOS: `python3 scripts/install-mac-host.py` currently registers the helper for Firefox.

### Firefox

A temporary load is the usual way to run this add-on from a source checkout. Firefox unloads a temporary add-on when Firefox quits.

1. Open Firefox.
2. Go to `about:debugging`.
3. Click **This Firefox**.
4. Click **Load Temporary Add-on…**.
5. Open the Clipper `extension` folder and choose `manifest.json`.
6. If Firefox asks, allow Clipper to exchange messages with programs other than Firefox.
7. Open a YouTube video and click the Clipper toolbar icon. Pin it from the extensions menu if it is hidden.

To reload after a change: `about:debugging` → **This Firefox** → Clipper → **Reload**. Then refresh the YouTube tab.

To open settings: click the gear in the Clipper popup, or go to `about:addons` → Clipper → the three-dot menu → **Preferences**.

On Windows, `ClipperSetup.exe` also installs Firefox startup files so the add-on comes back every time Firefox starts. Quit Firefox completely once after that install, then open it again.

A normal Firefox release will not keep an unsigned add-on installed from a file after restart. Use the temporary load above, or the Windows installer.

### Chrome

Chrome will not install a packed Clipper extension unless it comes from the Chrome Web Store. For a source checkout, load the unpacked folder. That unpacked add-on stays loaded after Chrome closes.

1. Open Chrome.
2. Go to `chrome://extensions`.
3. Turn on **Developer mode** in the top-right corner.
4. Click **Load unpacked**.
5. Select the Clipper `extension` folder, the folder that contains `manifest.json`. Do not select a parent folder.
6. Confirm Clipper appears in the list. The ID should be `kgekmmpoccjojaimikdjbamifdgdjfph`.
7. Click the puzzle icon in the toolbar and pin Clipper.
8. Open a YouTube video and click the Clipper icon.

To reload after a change: `chrome://extensions` → Clipper → the reload arrow. Then refresh the YouTube tab.

To open settings: click the gear in the Clipper popup, or `chrome://extensions` → Clipper → **Details** → **Extension options**.

If Chrome says the native helper is missing, the helper is not registered for Chrome yet. On Windows, run `scripts\build-native-host.ps1`. Chrome on Mac still needs that helper registered before a save can work.

### Edge

Edge uses the same unpacked folder as Chrome.

1. Open Edge.
2. Go to `edge://extensions`.
3. Turn on **Developer mode**.
4. Click **Load unpacked**.
5. Select the Clipper `extension` folder, the folder that contains `manifest.json`.
6. Pin Clipper from the toolbar extensions menu if needed.
7. Open a YouTube video and click the Clipper icon.

To reload after a change: `edge://extensions` → Clipper → **Reload**. Then refresh the YouTube tab.

To open settings: click the gear in the Clipper popup, or `edge://extensions` → Clipper → **Details** → **Extension options**.

On Windows, `scripts\build-native-host.ps1` registers the native helper for Edge as well as Chrome.

### Brave and other Chromium browsers

These browsers load the same unpacked folder.

1. Open the browser.
2. Go to that browser's extensions page:
   - Brave: `brave://extensions`
   - Chromium: `chrome://extensions`
   - Opera: `opera://extensions`
3. Turn on **Developer mode**.
4. Click **Load unpacked**.
5. Select the Clipper `extension` folder.
6. Pin Clipper, then open a YouTube video.

Reload the add-on from that same extensions page after a change, then refresh the YouTube tab.

Each Chromium browser looks for the native helper in its own folder. Chrome and Edge are the Chromium browsers the Windows helper script registers today.

## Start it

Build the window once, then start Clipper:

```powershell
cd ui
npm install
npm run build
cd ..
.\Open Clipper.bat
```

That opens the Clipper window. Leave it open while you save. Closing the window stops the program that receives saves.

Load the add-on in the browser you use, as described above. After a change to the add-on, reload it in that browser and refresh the YouTube tab.

The popup can leave the folder blank. A blank folder means the `clips` folder next to `server.py`. Typing a folder, or picking one in the Clipper window, is where the finished file is moved.

Quality, padding, and the download mode still live on the add-on settings page. Open that page from the gear in the popup. In Firefox you can also use **about:addons → Clipper → Preferences**. In Chrome or Edge, use the add-on's **Details** page → **Extension options**.

## How a save moves

1. The add-on asks the local helper for this computer's Clipper token, then sends the link, marks, name, and folder to `http://127.0.0.1:8734`.
2. The window queues that save and runs one download at a time.
3. yt-dlp fetches the media, then ffmpeg writes the clip into the project's `clips` folder.
4. When the file is finished, Clipper moves it to the folder you chose.

The bar sits near 20% when the download starts and near 90% when that download finishes. The rest of the bar is finding the video, cutting, and moving the file. The percent is a guide, not a byte count.

Note: look for two streams messing up the loading bar. Best-quality saves often download video and audio separately, and each stream reports its own 0–100%. Reinvestigate the loading bar.

## Repository layout

```
host/agent.py        The program the add-on talks to, and the WebView2 window
ui/                  The window face: React, Tailwind, and the built files
server.py            yt-dlp and ffmpeg
extension/           Browser add-on for Firefox, Chrome, and Edge
host/                Native-messaging helper used by the settings page
scripts/             Build, test, and uninstall helpers
```

## Tests

Unit tests stay off the network.

```powershell
py -3 -m pytest -q -m "not live"
```

Live cases hit real YouTube videos and are not part of CI:

```powershell
.\scripts\run-live-tests.ps1
```

## Uninstall

Use this when you want Clipper off the computer. The uninstaller stops the local program, undoes the Firefox and native-host setup, deletes clips saved inside the Clipper folder, and deletes that folder. Clips you already moved to another folder stay where they are.

### Before you start

1. Close the Clipper window.
2. If you saved clips into the repo's `clips` folder and want to keep them, copy them somewhere else first. Uninstall deletes that folder.
3. If you want to see the plan before anything is removed, run a dry run first.

Windows dry run:

```powershell
.\Uninstall Clipper.bat --dry-run
```

macOS dry run:

```bash
python3 scripts/uninstall.py --dry-run
```

The dry run prints every file, registration, package, and folder that would be removed. It does not delete anything.

### Uninstall a source checkout

On Windows, double-click `Uninstall Clipper.bat`, or run:

```powershell
.\Uninstall Clipper.bat
```

From a Windows terminal:

```powershell
py -3 scripts\uninstall.py
```

On macOS:

```bash
python3 scripts/uninstall.py
```

The script asks for confirmation. Pass `--yes` to skip that prompt:

```powershell
py -3 scripts\uninstall.py --yes
```

```bash
python3 scripts/uninstall.py --yes
```

By default this deletes the Clipper folder you ran it from. Pass `--keep-repo` if you want the source files to stay.

### Uninstall the Windows installer copy

If Clipper was installed with `ClipperSetup.exe`, use Windows Settings → Apps → Clipper → Uninstall, or run `Uninstall Clipper.bat` from the install folder. That path removes the installed copy under Program Files. It does not delete a separate source checkout.

Windows may ask for permission to remove Clipper's Firefox startup files from the Firefox install folder. Allow that prompt. If those files stay behind, Firefox can fail to start.

### What uninstall removes

- The running Clipper window and download processes
- Firefox startup files Clipper added: `clipper.cfg` and `clipper-autoconfig.js`
- Native-host registration for Firefox, and for Chrome or Edge if that helper was registered
- Desktop and Start menu shortcuts
- Clipper's app-data folder, including the local token and any yt-dlp copy Clipper updated for itself
- Clips saved in the repo's `clips` folder
- Generated files such as `ui\node_modules`, `tools`, and build output
- The Clipper folder itself, unless `--keep-repo` is set
- The Clipper Python package, if it was installed

### What uninstall leaves alone

- Clips saved outside the Clipper folder, including a folder you picked in the popup or the Clipper window
- Python, Firefox, and Node.js, unless you pass a `--remove` flag for that tool
- ffmpeg, yt-dlp, QuickJS, and pywebview, if they were already on this computer before Clipper was installed
- Any shared tool, if Clipper has no install snapshot. In that case uninstall keeps those tools unless you pass a `--remove` flag

The install snapshot is written by `Install Clipper.bat`, `python3 scripts/install.py`, the Windows installer, or the Mac host installer. It records which shared tools were already present. Uninstall uses that record so it only removes ffmpeg, yt-dlp, QuickJS, or pywebview when they were missing beforehand.

### Shared-tool flags

Keep a tool even if Clipper would otherwise remove it:

```powershell
py -3 scripts\uninstall.py --keep-ffmpeg --keep-yt-dlp --keep-quickjs --keep-pywebview
```

Remove a tool even if it was already installed:

```powershell
py -3 scripts\uninstall.py --remove-ffmpeg --remove-yt-dlp --remove-quickjs --remove-pywebview
```

Python, Firefox, and Node.js stay unless you ask for them to go:

```powershell
py -3 scripts\uninstall.py --remove-python --remove-firefox --remove-node
```

`--keep-python`, `--keep-firefox`, and `--keep-node` are accepted as well. `--keep-packages` leaves Clipper's Python packages installed. `--keep-repo` leaves the source folder, but still deletes clips saved in that folder's `clips` directory.

On macOS, use `python3 scripts/uninstall.py` with the same flags.

### After uninstall

1. Quit Firefox completely, then open it again. The Clipper add-on is loaded at startup, so it stays until Firefox restarts.
2. If the Clipper button is still on the toolbar after that restart, open `about:addons` and remove Clipper if it is listed.
3. If you used Chrome or Edge, remove the unpacked Clipper add-on from `chrome://extensions` or `edge://extensions`.
4. If Windows asked for permission and the Firefox startup files are still there, run `Uninstall Clipper.bat` again as administrator, or delete `clipper.cfg` and `defaults\pref\clipper-autoconfig.js` from the Firefox install folder.

## License

MIT. See `LICENSE`.
