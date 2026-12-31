"""Sets LMD up when needed, then starts it. Works on Windows, macOS and Linux.

Uses only the standard library, so any Python 3.11+ can run it:
    python launch.py               start the app
    python launch.py --setup-only  install or update everything, then exit
    python launch.py --yes         install FFmpeg without asking, if it's missing
    python launch.py --shortcuts   also add LMD to the desktop or app menu
    python launch.py --background  start without a console window (used by the shortcuts)
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lmd import shortcuts, updates
from lmd.progress import Progress, Step
from lmd.tools import find_tool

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


def run_quietly(*command, limit=None):
    """Run a program without showing its output. Returns (succeeded, output).

    After `limit` seconds the program is stopped and TimeoutExpired is raised.
    """
    as_root = limit and command[0] == "sudo"
    if as_root:  # only root can stop it, so have it stopped from the inside
        command = ["sudo", "timeout", "--foreground", str(limit), *command[1:]]
    # A file, because programs left behind by a stopped one would keep a pipe open.
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log,
                                   stderr=subprocess.STDOUT, **HIDDEN)
        try:
            code = process.wait(None if as_root else limit)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            raise
        if as_root and code == 124:  # how `timeout` reports that it stopped the program
            raise subprocess.TimeoutExpired(command, limit)
        log.seek(0)
        return code == 0, log.read().decode("utf-8", "replace")


def pip(*args):
    return [PYTHON, "-m", "pip", "--disable-pip-version-check", *args]


def download_sizes(*packages):
    """Ask what pip would download. Returns {file name: bytes}, or {} if that's unknown."""
    result = subprocess.run(pip("install", "--quiet", "--dry-run", "--report", "-", *packages),
                            capture_output=True, encoding="utf-8", errors="replace", **HIDDEN)

    def size(url):
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=10) as response:
            return int(response.headers["Content-Length"])

    try:
        urls = [item["download_info"]["url"] for item in json.loads(result.stdout)["install"]]
        with ThreadPoolExecutor(8) as pool:
            return dict(zip([url.rsplit("/")[-1] for url in urls], pool.map(size, urls)))
    except (ValueError, KeyError, TypeError, OSError):
        return {}


def install_packages(progress, step, *packages):
    """Install packages and report the download to the progress bar. Returns (succeeded, output)."""
    # "raw" reports bytes in a form made for other programs; pip has it since 24.1.
    if "raw" not in run_quietly(*pip("install", "--help"))[1]:
        run_quietly(*pip("install", "--quiet", "--upgrade", "pip"))
    raw = "raw" in run_quietly(*pip("install", "--help"))[1]
    sizes = download_sizes(*packages)
    if sizes:
        step.size = sum(sizes.values())

    process = subprocess.Popen(
        pip("install", "--progress-bar", "raw" if raw else "off", *packages),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}, **HIDDEN)
    output = []
    finished_files, current, so_far, last = 0, 0, 0, time.monotonic()
    progress.begin("download")
    for line in process.stdout:
        line = line.strip()
        now = time.monotonic()
        if match := re.match(r"Progress (\d+) of \d+", line):
            received = int(match[1])
            progress.received("download", finished_files + received, received - so_far, now - last)
            so_far, last = received, now
            continue
        output.append(line)
        if match := re.match(r"(Downloading|Using cached) (\S+)", line):
            finished_files += current
            current = sizes.get(match[2].rsplit("/")[-1], 0)
            so_far, last = 0, now
            progress.received("download", finished_files)
        elif line.startswith("Installing collected packages"):
            progress.begin("install")
    return process.wait() == 0, "\n".join(output)


def set_up(assume_yes):
    """Install whatever is missing, behind a single progress bar."""
    new_venv = not venv_works()
    new_packages = new_venv or read(INSTALLED) != read(REQUIREMENTS)
    if not new_packages:
        INSTALLED.touch()  # an update makes requirements.txt newer, which the Mac app takes for missing setup
    ffmpeg_commands = choose_ffmpeg_install(assume_yes)  # asks first, so the rest can run alone
    if not (new_packages or ffmpeg_commands):
        update_downloader()
        return

    # Typical sizes and times. Real ones replace them as they become known.
    download = Step(size=130e6, measured=True)
    steps = {}
    if new_venv:
        steps["venv"] = Step(seconds=8)
    if new_packages:
        steps |= {"check": Step(seconds=5), "download": download, "install": Step(seconds=10 if os.name == "nt" else 5)}
    if ffmpeg_commands:
        steps["ffmpeg"] = Step(seconds=20, size=250e6 if os.name == "nt" else 100e6)

    failure = ffmpeg_problem = None
    with Progress("Setting up LMD", **steps) as progress:
        if new_venv:
            progress.begin("venv")
            succeeded, output = run_quietly(sys.executable, "-m", "venv", "--clear", VENV)
            if not succeeded:
                failure = (f"{output}\nERROR: Could not create the virtual environment. "
                           "On Debian or Ubuntu, install it with: sudo apt install python3-venv")
        if new_packages and not failure:
            progress.begin("check")
            succeeded, output = install_packages(progress, download, "-r", REQUIREMENTS)
            if succeeded:
                INSTALLED.write_text(read(REQUIREMENTS), encoding="utf-8")
                UPDATED.touch()
            else:
                failure = (f"{last_lines(output)}\nERROR: Could not install LMD's components. "
                           "The reason is above; if it is unclear, check your internet connection.")
        if ffmpeg_commands and not failure:
            progress.begin("ffmpeg")
            output = []
            try:
                for limit, command in ffmpeg_commands:
                    output.append(run_quietly(*command, limit=limit)[1])
            except subprocess.TimeoutExpired:
                output.append("The download was too slow, so LMD stopped waiting for it.")
            if not has_ffmpeg():
                ffmpeg_problem = "\n".join(output)
        progress.succeeded = not failure
    if failure:
        sys.exit(failure)
    if ffmpeg_problem is not None:
        print(f"{last_lines(ffmpeg_problem)}\nFFmpeg could not be installed. The reason is above. "
              "To try again, repeat the setup.", flush=True)


def last_lines(text):
    return "\n".join(text.strip().splitlines()[-15:])


def update_downloader():
    if UPDATED.exists() and time.time() - UPDATED.stat().st_mtime < UPDATE_EVERY:
        return
    with Progress("Checking for updates", update=Step(seconds=6)) as progress:
        progress.begin("update")
        progress.succeeded = run_quietly(*pip("install", "--upgrade", "yt-dlp[default,deno]"))[0]
    if progress.succeeded:
        UPDATED.touch()
    else:
        print("Continuing with the installed version.", flush=True)


def ffmpeg_install_commands():
    """Commands that install FFmpeg with this system's package manager, if it has one.

    Each comes with the seconds it may take, or None if stopping it could do harm.
    """
    if sys.platform == "win32":
        winget = find_tool("winget")
        return winget and [(900, [winget, "install", "--id", "Gyan.FFmpeg", "--exact", "--source", "winget",
                                  "--accept-package-agreements", "--accept-source-agreements"])]
    if sys.platform == "darwin":
        brew = find_tool("brew")
        return brew and [(900, [brew, "install", "ffmpeg"])]
    apt = find_tool("apt-get")
    packages = ["ffmpeg", "libegl1", "libxcb-cursor0"]  # the two libraries are for the app's window
    return apt and [(300, ["sudo", apt, "update"]),
                    (600, ["sudo", apt, "install", "-y", "--download-only", *packages]),
                    (None, ["sudo", apt, "install", "-y", *packages])]


def confirm(question):
    try:
        return input(f"{question} (Y/N) ").strip().lower() in ("y", "yes")
    except EOFError:  # started without a terminal
        print()
        return False


def has_ffmpeg():
    return bool(find_tool("ffmpeg") and find_tool("ffprobe"))


def choose_ffmpeg_install(assume_yes):
    """Return the commands to install FFmpeg, or [] if it's there or not wanted.

    The app still opens without it and explains what's missing.
    """
    if BACKGROUND or has_ffmpeg():  # in the background, nobody could answer
        return []
    print("LMD needs FFmpeg to convert and merge downloads, and it isn't installed.", flush=True)
    commands = ffmpeg_install_commands()
    if not commands:
        print("Install it from https://ffmpeg.org/download.html", flush=True)
        return []
    if not (assume_yes or confirm("Install it now?")):
        return []
    if commands[0][1][0] == "sudo":
        run("sudo", "-v")  # ask for the password now, not in the middle of the progress bar
    return commands


def main():
    if sys.version_info < (3, 11):
        sys.exit("ERROR: Python 3.11 or newer is required.")
    os.chdir(ROOT)
    if "--update-app" in sys.argv[1:]:
        return update_mac_app(int(sys.argv[-1]))
    set_up(assume_yes="--yes" in sys.argv[1:])
    if "--shortcuts" in sys.argv[1:]:
        shortcuts.create(PYTHON)
    elif sys.platform == "darwin":
        try:
            shortcuts.refresh_mac(PYTHON)
        except (OSError, subprocess.SubprocessError) as error:  # no reason not to start
            print(f"Could not refresh LMD.app: {error}", flush=True)
    if "--setup-only" in sys.argv[1:]:
        return 0
    os.environ["LMD_LAUNCHED"] = "1"  # tells the app that it can offer updates
    code = run(PYTHON, "-m", "lmd")
    return update_and_restart() if code == updates.UPDATE_CODE else code


def install_update():
    """Install the newest version while the app is closed. Returns "ok" or what went wrong."""
    try:
        updates.install()
        return "ok"
    except Exception as error:
        print(f"Could not update: {error}", flush=True)
        return str(error) or type(error).__name__


def update_mac_app(process):
    """Update once LMD.app, running as `process`, has closed. Then open it again."""
    for _ in range(100):
        try:
            os.kill(process, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    return run("open", os.environ["LMD_APP"], "--args", install_update())


def update_and_restart():
    os.environ["LMD_UPDATE_RESULT"] = install_update()
    # A new process, because this one still runs the old code.
    code = run(sys.executable, ROOT / "launch.py", *(["--background"] if BACKGROUND else []))
    return 0 if BACKGROUND else code  # in the background, it has already shown its own error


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
