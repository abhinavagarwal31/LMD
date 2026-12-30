"""Sets LMD up when needed, then starts it. Works on Windows, macOS and Linux.

Uses only the standard library, so any Python 3.11+ can run it:
    python launch.py               start the app
    python launch.py --setup-only  install or update everything, then exit
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / "venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = ROOT / "requirements.txt"
INSTALLED = VENV / ".lmd-installed"  # touched after installing requirements.txt
UPDATED = VENV / ".lmd-updated"  # touched after each yt-dlp update
UPDATE_EVERY = 7 * 24 * 3600  # sites change often and old versions stop working


def modified(path):
    return path.stat().st_mtime if path.exists() else 0


def venv_works():
    try:
        return subprocess.run([PYTHON, "-c", ""], capture_output=True).returncode == 0
    except OSError:
        return False


def pip_install(*args):
    command = [PYTHON, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *args]
    return subprocess.run(command).returncode == 0


def set_up():
    if not venv_works():
        print(f"First run: setting up with Python {sys.version.split()[0]}. This can take a few minutes.", flush=True)
        if subprocess.run([sys.executable, "-m", "venv", "--clear", VENV]).returncode != 0:
            sys.exit("ERROR: Could not create the virtual environment. "
                     "On Debian or Ubuntu, install it with: sudo apt install python3-venv")
    if modified(INSTALLED) < modified(REQUIREMENTS):
        print("Installing dependencies...", flush=True)
        if not pip_install("-r", REQUIREMENTS):
            sys.exit("ERROR: Could not install dependencies. The reason is above; if it is unclear, check your internet connection.")
        INSTALLED.touch()
        UPDATED.touch()
    elif time.time() - modified(UPDATED) > UPDATE_EVERY:
        print("Checking for a newer yt-dlp...", flush=True)
        if pip_install("--upgrade", "yt-dlp[default,deno]"):
            UPDATED.touch()
        else:
            print("Update failed; continuing with the installed version.", flush=True)


def main():
    if sys.version_info < (3, 11):
        sys.exit("ERROR: Python 3.11 or newer is required.")
    os.chdir(ROOT)
    set_up()
    if "--setup-only" in sys.argv[1:]:
        return 0
    return subprocess.run([PYTHON, ROOT / "main.py"]).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
