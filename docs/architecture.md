# How Clipper runs

Clipper is a browser add-on plus a program on this computer.

```
YouTube tab
  -> Clipper add-on
    -> native helper com.clipper.host
      -> Clipper window on 127.0.0.1:8734
        -> clipper --job
          -> yt-dlp, then ffmpeg
            -> clips folder, then the folder you chose
```

## Parts

| Part | Role |
| --- | --- |
| `extension/` | Toolbar popup, in and out marks, save request |
| `com.clipper.host` | Native helper that hands the add-on this computer's Clipper token |
| `clipper.py` | One entry: window, helper, or download |
| `host/agent.py` | Queue, local HTTP API, desktop window |
| `server.py` | yt-dlp download and ffmpeg cut |
| `ui/` | Window face |

## Save path

1. The add-on asks the native helper for this computer's Clipper token.
2. The add-on sends the link, marks, name, and folder to `http://127.0.0.1:8734`.
3. The window queues that save and runs one download at a time.
4. `clipper --job` starts in the background. yt-dlp fetches the media, then ffmpeg writes the clip into the project's `clips` folder.
5. When the file is finished, Clipper moves it to the folder you chose.

The window reads `host/job.json` for the log and the percent. The bar sits near 20% when the download starts and near 90% when that download finishes. The rest of the bar is finding the video, cutting, and moving the file.

## Local only

The add-on talks to Clipper on this computer. Saves require the local token. A website origin is refused. Details are in [privacy.md](privacy.md).
