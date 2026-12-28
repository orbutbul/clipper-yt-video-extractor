# Changelog

All notable changes to Clipper are recorded here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses the add-on version in `extension/manifest.json`.

## [Unreleased]

- README badges, download buttons, and a troubleshooting section
- Issue templates, security policy, and Dependabot updates
- Standalone and Mac packages now include `START.txt`, `LICENSE`, and `README.md`

## [1.8.0] - 2026-12-27

### Added

- Windows standalone zip that runs without a separate Python install
- Frozen Clipper executable that includes the host modules
- Unsigned add-on packed as `dist/clipper.xpi`
- Chrome and Edge support next to Firefox
- Mac native helper registration for Firefox, Chrome, and Edge
- Shared Clipper entry point for the window, browser helper, and downloads

### Changed

- Saves wait for the native helper token before the timeout
- Firefox startup hooks are no longer written
- Dual-browser install is described in the README

### Fixed

- Frozen saves no longer abort before the helper token arrives

## [1.6.2] - 2026-12-22

### Added

- Desktop window with queue, progress, log, and saved clips
- Windows installer snapshot and uninstaller
- Native helper on Mac
- yt-dlp update from the Clipper window

### Changed

- Clip duration is read with ffmpeg
- The Clipper window uses the OS webview

## [1.0.0] - 2026-12-16

### Added

- Local yt-dlp clip server
- Firefox add-on with in and out marks
- Native messaging host for background saves
- CI compile check and unit tests

[Unreleased]: https://github.com/orbutbul/clipper-yt-video-extractor/compare/v1.8.0...HEAD
[1.8.0]: https://github.com/orbutbul/clipper-yt-video-extractor/releases/tag/v1.8.0
[1.6.2]: https://github.com/orbutbul/clipper-yt-video-extractor/compare/v1.0.0...v1.8.0
[1.0.0]: https://github.com/orbutbul/clipper-yt-video-extractor/commit/9cdc90c
