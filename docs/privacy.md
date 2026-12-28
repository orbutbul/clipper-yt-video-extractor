# Privacy

Clipper saves clips on the computer that runs it. It does not send the video to a Clipper server.

## What stays on this computer

- The Clipper window, queue, log, and history
- The local token in Clipper's app-data folder
- Clips written to the `clips` folder or a folder you chose
- Native-helper registration for Firefox, Chrome, and Edge

## What leaves this computer

- yt-dlp contacts YouTube to fetch the media you asked to save
- Clipper can check GitHub for a newer yt-dlp release when you use Update yt-dlp
- The Windows installer build downloads pinned copies of yt-dlp, ffmpeg, and QuickJS

The add-on talks to `127.0.0.1` and to the native helper. It does not upload the saved file.

## Token

Saves require this computer's Clipper token. The add-on reads that token through the native helper. A request from a website origin is refused.

## Uninstall

Uninstall removes Clipper's app-data folder, including the local token. Clips you already moved to another folder stay where they are. See the README uninstall section for the full list.
