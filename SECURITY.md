# Security

Clipper downloads YouTube media on the computer that runs it. The browser
add-on talks to `127.0.0.1:8734` and to the native helper `com.clipper.host`.
Saves require the local Clipper token.

## Supported versions

Security fixes land on the latest release and on `main`.

| Version | Supported |
| --- | --- |
| 1.8.x | Yes |
| Older | No |

## Report a vulnerability

Use GitHub's private vulnerability reporting for this repository:

https://github.com/orbutbul/clipper-yt-video-extractor/security/advisories/new

If that form is unavailable, open a private report through the repository
Security tab. Include:

- Clipper version
- Operating system and browser
- Whether the install is a source checkout, the standalone zip, or `ClipperSetup.exe`
- Steps to reproduce
- The impact you observed

Please give a reasonable window to investigate before any public write-up.

## What to expect

- Confirmation that the report arrived
- A fix or a note that the report is out of scope
- Credit in the release notes if you want it

Do not attach Clipper tokens, browser profiles, or saved clips that you do
not want to share.
