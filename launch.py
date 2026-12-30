"""Sets LMD up when needed, then starts it. Works on Windows, macOS and Linux.

Uses only the standard library, so any Python 3.11+ can run it:
    python launch.py               start the app
    python launch.py --setup-only  install or update everything, then exit
    python launch.py --yes         install FFmpeg without asking, if it's missing
    python launch.py --shortcuts   also add LMD to the desktop or app menu
    python launch.py --background  start without a console window (used by the shortcuts)
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import shortcuts
from progress import Progress
from tools import find_tool

ROOT = Path(__file__).resolve().parent
VENV = ROOT / "venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = ROOT / "requirements.txt"
LOG = ROOT / "lmd.log"  # output of the last start without a console
INSTALLED = VENV / ".lmd-installed"  # copy of the requirements.txt that was installed
UPDATED = VENV / ".lmd-updated"  # touched after each yt-dlp update
UPDATE_EVERY = 7 * 24 * 3600  # sites change often and old versions stop working


BACKGROUND = "--background" in sys.argv[1:]
# Keeps Windows from flashing a console window for each program we run.
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if BACKGROUND and os.name == "nt" else {}


def read(path):
    return path.read_text(encoding="utf-8") if path.exists() else None


def run(*command):
    """Run a program and return its exit code."""
    return subprocess.run(command, stdout=sys.stdout, stderr=sys.stderr, **HIDDEN).returncode


def venv_works():
    try:
        return subprocess.run([PYTHON, "-c", ""], capture_output=True, **HIDDEN).returncode == 0
    except OSError:
        return False


def pip_install(label, *args):
    """Install packages with a progress bar. Prints pip's output only if it fails."""
    version = subprocess.run([PYTHON, "-m", "pip", "--version"], capture_output=True, text=True, **HIDDEN).stdout
    numbers = re.match(r"pip (\d+)\.(\d+)", version)
    # "raw" reports bytes in a form made for other programs; pip has it since 24.1.
    raw = numbers and tuple(map(int, numbers.groups())) >= (24, 1)
    command = [PYTHON, "-m", "pip", "install", "--disable-pip-version-check",
               "--progress-bar", "raw" if raw else "off", *args]
    output = []
    with Progress(label) as progress:
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}, **HIDDEN)
        current = label
        for line in process.stdout:
            line = line.strip()
            if size := re.match(r"Progress (\d+) of (\d+)", line):
                progress.update(current, *map(int, size.groups()))
                continue
            output.append(line)
            if (file := re.match(r"Downloading (\S+)", line)) and not file[1].endswith(".metadata"):
                current = "Downloading " + file[1].rsplit("/")[-1].split("-")[0]
                progress.update(current)
            elif line.startswith("Installing collected packages"):
                progress.update("Installing")
        progress.succeeded = process.wait() == 0
    if not progress.succeeded:
        print("\n".join(output[-15:]), flush=True)
    return progress.succeeded


def set_up():
    if not venv_works():
        print(f"First run: setting up with Python {sys.version.split()[0]}. This can take a few minutes.", flush=True)
        with Progress("Preparing") as progress:
            progress.succeeded = run(sys.executable, "-m", "venv", "--clear", VENV) == 0
        if not progress.succeeded:
            sys.exit("ERROR: Could not create the virtual environment. "
                     "On Debian or Ubuntu, install it with: sudo apt install python3-venv")
    if read(INSTALLED) != read(REQUIREMENTS):
        if not pip_install("Installing components", "-r", REQUIREMENTS):
            sys.exit("ERROR: Could not install dependencies. The reason is above; if it is unclear, check your internet connection.")
        INSTALLED.write_text(read(REQUIREMENTS), encoding="utf-8")
        UPDATED.touch()
    elif not UPDATED.exists() or time.time() - UPDATED.stat().st_mtime > UPDATE_EVERY:
        if pip_install("Checking for a newer yt-dlp", "--upgrade", "yt-dlp[default,deno]"):
            UPDATED.touch()
        else:
            print("Update failed; continuing with the installed version.", flush=True)


def ffmpeg_install_commands():
    """Commands that install FFmpeg with this system's package manager, if it has one."""
    if sys.platform == "win32":
        winget = find_tool("winget")
        return winget and [[winget, "install", "--id", "Gyan.FFmpeg", "--exact", "--source", "winget",
                            "--accept-package-agreements", "--accept-source-agreements"]]
    if sys.platform == "darwin":
        brew = find_tool("brew")
        return brew and [[brew, "install", "ffmpeg"]]
    apt = find_tool("apt-get")  # the two libraries are for the app's window
    return apt and [["sudo", apt, "update"],
                    ["sudo", apt, "install", "-y", "ffmpeg", "libegl1", "libxcb-cursor0"]]


def confirm(question):
    try:
        return input(f"{question} (Y/N) ").strip().lower() in ("y", "yes")
    except EOFError:  # started without a terminal
        print()
        return False


def has_ffmpeg():
    return bool(find_tool("ffmpeg") and find_tool("ffprobe"))


def ensure_ffmpeg(assume_yes):
    """Offer to install FFmpeg. The app still opens without it and explains what's missing."""
    if has_ffmpeg():
        return
    print("FFmpeg is needed to convert and merge downloads, and it isn't installed.", flush=True)
    commands = ffmpeg_install_commands()
    if not commands:
        print("Install it from https://ffmpeg.org/download.html", flush=True)
        return
    if not (assume_yes or confirm("Install it now?")):
        return
    for command in commands:
        run(*command)
    print("FFmpeg is ready." if has_ffmpeg() else "FFmpeg could not be installed. See above.", flush=True)


def main():
    if sys.version_info < (3, 11):
        sys.exit("ERROR: Python 3.11 or newer is required.")
    os.chdir(ROOT)
    set_up()
    if not BACKGROUND:  # nobody could answer; the app itself explains what's missing
        ensure_ffmpeg(assume_yes="--yes" in sys.argv[1:])
    if "--shortcuts" in sys.argv[1:]:
        shortcuts.create()
    if "--setup-only" in sys.argv[1:]:
        return 0
    return run(PYTHON, ROOT / "main.py")


def run_in_background():
    """Run main() with its output in a log file, and show a message if it fails."""
    with open(LOG, "w", encoding="utf-8", errors="replace", buffering=1) as log:
        sys.stdout = sys.stderr = log
        try:
            code = main()
        except SystemExit as error:
            code = 1
            print(error, flush=True)
    if code and sys.platform == "win32":
        import ctypes
        details = "\n".join(LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-8:])
        ctypes.windll.user32.MessageBoxW(None, f"{details}\n\nFull log: {LOG}", "LMD stopped unexpectedly", 0x10)
    os._exit(code)  # the usual shutdown would write to the closed log


if __name__ == "__main__":
    try:
        if BACKGROUND:
            run_in_background()
        sys.exit(main())
    except KeyboardInterrupt:
        pass
