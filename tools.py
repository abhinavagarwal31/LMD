"""Finds external programs. Standard library only, because launch.py needs it too."""
import glob
import os
import shutil
import sys


def _extra_dirs():
    """Places package managers install to.

    Apps that aren't started from a terminal, or that were already open during
    the install, often don't have these in PATH.
    """
    if os.name == "nt":
        winget = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet")
        return [
            os.path.join(sys.prefix, "Scripts"),
            os.path.join(winget, "Links"),
            *glob.glob(os.path.join(winget, "Packages", "Gyan.FFmpeg*", "*", "bin")),
            os.path.expandvars(r"%ProgramData%\chocolatey\bin"),
            os.path.expanduser(r"~\scoop\shims"),
        ]
    return [
        os.path.join(sys.prefix, "bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
        os.path.expanduser("~/.deno/bin"),
    ]


def find_tool(name):
    """Return the full path of an executable, or None."""
    return shutil.which(name) or shutil.which(name, path=os.pathsep.join(_extra_dirs()))
