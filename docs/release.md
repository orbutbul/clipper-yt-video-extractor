# Releases and checksums

A Clipper GitHub release is the download page. Attach the files people actually run, plus checksums.

## Release files

### Clipper-standalone.zip

The Windows download for people who do not want to install Python. Unzip it, keep the folder together, and run `Start Clipper.bat` or `Clipper.exe`. The folder includes the frozen program, the window, the add-on, `START.txt`, `LICENSE`, and private copies of yt-dlp, ffmpeg, and QuickJS.

Build it with:

```powershell
.\Package Clipper.bat
```

That writes `dist\ClipperStandalone` and `dist\Clipper-standalone.zip`.

### clipper.xpi

The packed browser add-on. Firefox can install this file. Chrome and Edge need Load unpacked unless the add-on is store-signed.

Build it with:

```bash
python3 scripts/pack-extension.py
```

That writes `dist/clipper.xpi`. The current file is unsigned. Signing is described in [signing.md](signing.md).

### ClipperMac.zip

The frozen Mac folder. Build it on the same architecture that will run it:

```bash
python3 scripts/package_mac.py
```

That writes `dist/ClipperMac` and `dist/ClipperMac.zip`. An Intel Mac build is not an Apple Silicon build.

### SHA256SUMS.txt

The checksum list for the release files. After the packages exist:

```bash
python3 scripts/write_checksums.py
```

That writes `dist/SHA256SUMS.txt`. Each line is a SHA-256 hash and a file name. A downloader can confirm the zip or installer they received is the file you published.

On Windows:

```powershell
Get-FileHash .\Clipper-standalone.zip -Algorithm SHA256
```

On macOS:

```bash
shasum -a 256 ClipperMac.zip
```

Compare that hash with the matching line in `SHA256SUMS.txt`.

## Other build outputs

- `ClipperSetup.exe` is the Windows installer from `.\installer\build.ps1`. Attach it when you have built it.
- `Clipper-portable.zip` is the older Python folder from `Package Clipper.bat --portable-only`.

## Publish checklist

1. Bump the add-on version in `extension/manifest.json`, `installer/Clipper.iss`, and `pyproject.toml` together.
2. Record the change in `CHANGELOG.md`.
3. Build the Windows zip, installer if you have a Windows machine, add-on, and Mac zip.
4. Run `python3 scripts/write_checksums.py`.
5. Create a GitHub release and attach the files plus `SHA256SUMS.txt`.
6. Confirm CI is green on `main`.
