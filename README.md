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

When there is a new version, LMD shows an **Update** button at the top right. It installs the update and reopens LMD, and your settings are kept. Pasting the same line again also works. Once a week LMD also checks for a newer yt-dlp when it starts, because sites change often and old versions stop working.

## For developers
```bash
git clone https://github.com/abhinavagarwal31/LMD.git
cd LMD
```

Then start it:
- **Windows**: `.\LMD.bat`
- **Mac or Linux**: `./LMD.command`

The first start sets everything up inside this folder, with the same offer to install Python and FFmpeg. To update, run `git pull`. Installed copies offer an update once `__version__` in `lmd/__init__.py` is higher on `main`, so raise it for each release. To get an app icon that starts this copy, run `python3 launch.py --shortcuts` (`python` on Windows).

If YouTube blocks your connection for a while, LMD waits and tries again by itself: after 1 hour, then another hour, then 2 more. If it's urgent, switch to another network, such as your phone's hotspot, and press **Try now**.

If downloads that used to work start failing for another reason, update yt-dlp:
```bash
venv/bin/python -m pip install --upgrade "yt-dlp[default,deno]"        # Mac, Linux
venv\Scripts\python -m pip install --upgrade "yt-dlp[default,deno]"    # Windows
```

## Files
- Downloads go to `LMD` inside your Downloads folder unless you choose another one.
- Names look like `Title [video id].mp3` or `Title [video id] 1080p.mp4`. The ID keeps videos with the same title apart.
- Your choices are remembered in `settings.ini` in this folder.

## Project layout
| | |
|---|---|
| `lmd/` | The app: window (`ui.py`, `hud.py`), downloads (`downloader.py`) and setup helpers |
| `assets/` | Icons |
| `tests/` | Tests |
| `launch.py` | Sets LMD up when needed, then starts it |
| `LMD.bat`, `LMD.command` | Find or install Python, then run `launch.py` |
| `install.ps1`, `install.sh` | The one-line installers |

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
