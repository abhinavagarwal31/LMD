"""Finds and installs new versions of LMD. Standard library only.

The app looks for a new version and exits with UPDATE_CODE if the user wants it.
launch.py then calls install() while the app is closed, and starts it again.
"""
import filecmp
import io
import os
import re
import shutil
import tarfile
import urllib.request
from pathlib import Path, PurePosixPath

from . import __version__

ROOT = Path(__file__).resolve().parent.parent  # the project folder
UPDATE_CODE = 42
VERSION_URL = "https://raw.githubusercontent.com/abhinavagarwal31/LMD/main/lmd/__init__.py"
ARCHIVE_URL = "https://github.com/abhinavagarwal31/LMD/archive/refs/heads/main.tar.gz"


def can_update():
    """Git clones update with `git pull`, and only launch.py can install an update."""
    return "LMD_LAUNCHED" in os.environ and not (ROOT / ".git").exists()


def new_version():
    """Return the newest version if it's newer than this one, else None."""
    with urllib.request.urlopen(VERSION_URL, timeout=15) as response:
        latest = _version_in(response.read().decode("utf-8"))
    return latest if _numbers(latest) > _numbers(__version__) else None


def install(root=ROOT):
    """Replace the program's files with the newest ones, or change nothing and raise."""
    work = root / ".update"
    new, old = work / "new", work / "old"
    shutil.rmtree(work, ignore_errors=True)
    replaced = []
    try:
        old.mkdir(parents=True)
        with urllib.request.urlopen(ARCHIVE_URL, timeout=30) as response:
            _unpack(response.read(), new)
        _check(new)
        for item in sorted(new.iterdir()):
            target, backup = root / item.name, old / item.name
            if item.is_file() and target.is_file() and filecmp.cmp(item, target, shallow=False):
                continue
            if target.exists():
                os.replace(target, backup)
            replaced.append((target, backup))
            os.replace(item, target)
    except BaseException:
        for target, backup in reversed(replaced):
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink(missing_ok=True)
            if backup.exists():
                os.replace(backup, target)
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _unpack(data, folder):
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive:
            parts = PurePosixPath(member.name).parts[1:]  # without the "LMD-main" folder
            if not member.isfile() or not parts:
                continue
            if ".." in parts:
                raise ValueError(f"Unexpected path in the download: {member.name}")
            path = folder.joinpath(*parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.extractfile(member).read())
            path.chmod(0o755 if member.mode & 0o100 else 0o644)


def _check(folder):
    """Refuse a download that is incomplete or can't run."""
    for name in ("launch.py", "requirements.txt", "lmd/__main__.py", "lmd/__init__.py"):
        if not (folder / name).is_file():
            raise ValueError(f"{name} is missing from the download")
    for path in folder.rglob("*.py"):
        compile(path.read_text(encoding="utf-8"), path.name, "exec")


def _version_in(text):
    return re.search(r'^__version__ = "([\d.]+)"', text, re.M)[1]


def _numbers(version):
    return tuple(int(part) for part in version.split("."))
