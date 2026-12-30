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

## Prerequisites
| | Windows | Mac | Linux (Debian, Ubuntu) |
|---|---|---|---|
| **Python 3.10+** | `winget install Python.Python.3.13` | `brew install python` | `sudo apt install python3 python3-venv` |
| **FFmpeg** | `winget install Gyan.FFmpeg` | `brew install ffmpeg` | `sudo apt install ffmpeg` |

On Linux, Qt may also need `sudo apt install libxcb-cursor0 libegl1`.

## Running
- **Windows**: double-click `LMD.bat`. Keep the console window open while you use the app.
- **Mac**: double-click `LMD.command`.
- **Linux**: run `./LMD.command` in a terminal.

The first run creates a virtual environment in this folder and installs everything into it. After that it checks for a newer yt-dlp once a week, because sites change often and old versions stop working. All of this lives in `launch.py`, which you can also run directly with `python launch.py`.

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
