# Install on Windows

Clipper has three Windows paths: the standalone zip, the installer, and a source checkout.

## Standalone zip

Use this when you want Clipper without installing Python.

1. Download `Clipper-standalone.zip` from the [latest release](https://github.com/orbutbul/clipper-yt-video-extractor/releases/latest).
2. Unzip the folder and keep every file together.
3. Run `Start Clipper.bat` or `Clipper.exe`.
4. Install the add-on as described in [addon.md](addon.md).
5. Leave the Clipper window open while you save.

The zip includes Python, yt-dlp, ffmpeg, QuickJS, the window, the add-on, `START.txt`, and `LICENSE`.

## Installer

Build `ClipperSetup.exe` on a Windows machine that has Python 3.11+, Node.js, and Inno Setup:

```powershell
.\installer\build.ps1
```

That writes `dist\ClipperSetup.exe`. Re-run it after a Clipper change. After you bump a tool version in `installer\tools.json`, re-run it with `-RefreshTools`.

The installer copies Clipper into Program Files, including private copies of yt-dlp, ffmpeg, and QuickJS, plus `clipper.xpi`. Start Clipper from the desktop icon before you save. Then install the add-on in the browser you use.

## Source checkout

```powershell
.\Install Clipper.bat
cd ui
npm install
npm run build
cd ..
.\Open Clipper.bat
```

A source checkout can use ffmpeg and a JavaScript runtime from `PATH`. Python 3.11 or newer is required.

## After install

1. Start the Clipper window and leave it open.
2. Load the add-on.
3. Open a YouTube video, press **I** for the start and **O** for the end, then Save.

A blank folder in the popup means the `clips` folder next to the Clipper program. Pick another folder in the popup or the Clipper window if you want the finished file moved there.
