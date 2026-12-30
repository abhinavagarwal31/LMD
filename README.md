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

## Install
Paste one line and press Return. It offers to install Python and FFmpeg if they are missing.

**Windows** (in PowerShell):
```powershell
irm https://raw.githubusercontent.com/abhinavagarwal31/LMD/main/install.ps1 | iex
```

**Mac or Linux** (in Terminal):
```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/abhinavagarwal31/LMD/main/install.sh)"
```

Then open LMD like any other app:
- **Windows**: the LMD icon on the desktop or in the Start menu.
- **Mac**: press Command-Space and type LMD. This needs [Homebrew](https://brew.sh) if Python or FFmpeg are missing.
- **Linux**: your applications menu. Automatic installation works on Debian 12+ and Ubuntu 24.04+.

To update LMD, paste the same line again. Your settings are kept. Once a week LMD also checks for a newer yt-dlp when it starts, because sites change often and old versions stop working.

## Run from a copy of the project
Start it with `LMD.bat` on Windows, or `LMD.command` on Mac and Linux. They set everything up inside the project folder. On a Mac, `make_app.command` creates an `LMD.app` that starts this copy.

If you downloaded the project as a ZIP, your system may block the launcher:
- **Windows**: before extracting, right-click the ZIP, choose **Properties**, tick **Unblock** and press **OK**.
- **Mac**: try to open it once, then go to **System Settings → Privacy & Security** and choose **Open Anyway**.

If downloads that used to work start failing, update yt-dlp:
```bash
venv/bin/python -m pip install --upgrade "yt-dlp[default,deno]"        # Mac, Linux
venv\Scripts\python -m pip install --upgrade "yt-dlp[default,deno]"    # Windows
```

## Files
- Downloads go to `LMD` inside your Downloads folder unless you choose another one.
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

## Uninstall
Delete the LMD folder and its icon. Your downloads are not touched.

| | Folder | Icon |
|---|---|---|
| **Windows** | `%LOCALAPPDATA%\LMD` | `LMD` on the desktop and in the Start menu |
| **Mac** | `~/Library/Application Support/LMD` | `~/Applications/LMD.app` |
| **Linux** | `~/.local/share/LMD` | `~/.local/share/applications/lmd.desktop` |

Python and FFmpeg stay installed, because other apps may use them.
