# Local Media Downloader

A completely FREE, local-only application to download high-quality audio and video. Built with Python, yt-dlp, and **PySide6 (Qt)**.

**No Ads. No Subscriptions. No Accounts.**

## Features
- **Audio**: 320 kbps MP3 with title, artist and cover art, or the original format without re-encoding.
- **Video**: Best available, H.264 for maximum compatibility, or capped at 1080p, 720p or 480p.
- **Batches**: Paste many links. Each gets its own progress, speed, time left and, if it fails, the reason.
- **Playlists**: Playlist links download every item, and an unavailable item doesn't stop the rest. A link to one video inside a playlist downloads only that video.
- **Cancel and retry**: Unfinished links stay in the box, so pressing Start again retries them.
- **Private**: Runs locally. No accounts or API keys.

## Running
Download the project (**Code → Download ZIP**), extract it, then:

- **Windows**: double-click `LMD.bat`. Keep the console window open while you use the app.
- **Mac**: double-click `LMD.command`.
- **Linux**: run `./LMD.command` in a terminal.

LMD needs **Python 3.11+** and **FFmpeg**. If either is missing, the launcher offers to install it with winget (Windows), [Homebrew](https://brew.sh) (Mac) or apt (Debian, Ubuntu). To install them yourself instead:

| Windows | Mac | Linux (Debian 12+, Ubuntu 24.04+) |
|---|---|---|
| `winget install Python.Python.3.13` | `brew install python` | `sudo apt install python3 python3-venv` |
| `winget install Gyan.FFmpeg` | `brew install ffmpeg` | `sudo apt install ffmpeg libegl1 libxcb-cursor0` |

The first run also creates a virtual environment in this folder and installs everything else into it. After that it checks for a newer yt-dlp once a week, because sites change often and old versions stop working.

### If your system blocks the launcher
Windows and macOS distrust scripts downloaded from the internet.

- **Windows**: before extracting, right-click the ZIP, choose **Properties**, tick **Unblock** and press **OK**.
- **Mac**: try to open it once, then go to **System Settings → Privacy & Security** and choose **Open Anyway**.

### Spotlight on a Mac
To start it from Spotlight on a Mac, double-click `make_app.command` once. It creates `LMD.app` in your personal Applications folder (`~/Applications`), which starts this copy of the project. Run it again if you move the project folder.

If downloads that used to work start failing, update yt-dlp:
```bash
venv/bin/python -m pip install --upgrade "yt-dlp[default,deno]"        # Mac, Linux
venv\Scripts\python -m pip install --upgrade "yt-dlp[default,deno]"    # Windows
```

## Files
- Downloads go to `dnlds/` in this folder unless you choose another one.
- Names look like `Title [video id].mp3` or `Title [video id] 1080p.mp4`. The ID keeps videos with the same title apart.
- Your choices are remembered in `settings.ini` in this folder.

## Tests
```bash
venv/bin/python -m unittest discover tests        # Mac, Linux
venv\Scripts\python -m unittest discover tests    # Windows
```
The tests use generated media and a local web server, so they need FFmpeg but no internet. GitHub runs them on Windows, macOS and Linux after every push.

## Disclaimer
This tool is for **Educational Use Only**.
- Only download content you own or have permission to download.
- Respect copyright laws and terms of service of the websites you visit.
- The developers are not responsible for misuse of this software.

## Cleanup
To delete the app, simply remove the project folder. Everything except Python and FFmpeg lives inside it, apart from `~/Applications/LMD.app` if you created it.
