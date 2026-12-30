"""Adds LMD to the places people open apps from. Standard library only."""
import os
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # the project folder


def create():
    if sys.platform == "win32":
        _create_windows()
    elif sys.platform == "darwin":
        _create_mac()
    else:
        _create_linux()


MAC_ID = "local.lmd.launcher"
MAC_LAUNCHER = r"""#!/bin/bash
PROJECT=@PROJECT@
alert() {
    osascript -e 'on run argv' -e 'display alert "LMD could not start" message (item 1 of argv)' -e 'end run' "$1" >/dev/null
}
if [ ! -f "$PROJECT/LMD.command" ]; then
    alert "The LMD folder is no longer at $PROJECT. Install LMD again, or run launch.py --shortcuts from its new location."
    exit 1
fi
cd "$PROJECT" || exit 1
# Setup takes minutes, so show it in Terminal. Otherwise start without one.
if [ ! -f venv/.lmd-installed ] || [ requirements.txt -nt venv/.lmd-installed ]; then
    exec open -a Terminal LMD.command
fi
LOG="$HOME/Library/Logs/LMD.log"
unset __CFBundleIdentifier
(./LMD.command </dev/null >"$LOG" 2>&1 || alert "$(tail -n 8 "$LOG")") &
"""


def _create_mac():
    """Build a small LMD.app that starts this folder's copy, so Spotlight finds it."""
    app = Path.home() / "Applications" / "LMD.app"
    if app.exists():
        try:
            ours = plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"] == MAC_ID
        except (OSError, KeyError, plistlib.InvalidFileException):
            ours = False
        if not ours:
            sys.exit(f"ERROR: A different app already exists at {app}. Nothing was changed.")

    def tool(*command):
        subprocess.run(command, check=True, capture_output=True)

    with tempfile.TemporaryDirectory() as folder:
        new = Path(folder) / "LMD.app"
        contents, iconset = new / "Contents", Path(folder) / "icon.iconset"
        for directory in (contents / "MacOS", contents / "Resources", iconset):
            directory.mkdir(parents=True)
        for size in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                pixels = str(size * scale)
                tool("sips", "-z", pixels, pixels, ROOT / "assets" / "icon.png",
                     "--out", iconset / f"icon_{size}x{size}{suffix}.png")
        tool("iconutil", "-c", "icns", iconset, "-o", contents / "Resources/icon.icns")
        (contents / "Info.plist").write_bytes(plistlib.dumps({
            "CFBundleName": "LMD",
            "CFBundleDisplayName": "LMD",
            "CFBundleIdentifier": MAC_ID,
            "CFBundleExecutable": "LMD",
            "CFBundleIconFile": "icon",
            "CFBundlePackageType": "APPL",
            "CFBundleShortVersionString": "1.0",
            "LSUIElement": True,  # the app it starts has its own Dock icon
            "LSArchitecturePriority": ["arm64", "x86_64"],
        }))
        launcher = contents / "MacOS/LMD"
        launcher.write_text(MAC_LAUNCHER.replace("@PROJECT@", shlex.quote(str(ROOT))), encoding="utf-8")
        launcher.chmod(0o755)
        tool("codesign", "--force", "--sign", "-", new)
        app.parent.mkdir(exist_ok=True)
        if app.exists():
            shutil.rmtree(app)
        shutil.move(new, app)
    tool("/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework"
         "/Support/lsregister", "-f", app)
    print(f"Created {app}")


def _create_linux():
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    entry = data / "applications" / "lmd.desktop"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(f"""[Desktop Entry]
Type=Application
Name=LMD
Comment=Download audio and video
Exec="{ROOT}/venv/bin/python" "{ROOT}/launch.py" --background
Icon={ROOT}/assets/icon.png
Terminal=false
Categories=AudioVideo;Network;
""", encoding="utf-8")
    print(f"Added LMD to the applications menu ({entry})")


def _create_windows():
    # The desktop is often moved into OneDrive, so ask Windows where it is.
    for folder_id in ("B4BFCC3A-DB2C-424C-B029-7FE99A87C641",  # desktop
                      "A77F5D77-2E2B-44C3-A6A2-ABA601054A51"):  # Start menu programs
        path = os.path.join(_known_folder(folder_id), "LMD.lnk")
        _save_link(path)
        print(f"Created {path}")


def _guid(text):
    import ctypes
    import uuid
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _known_folder(folder_id):
    import ctypes
    path = ctypes.c_wchar_p()
    ctypes.OleDLL("shell32").SHGetKnownFolderPath(_guid(folder_id), 0, None, ctypes.byref(path))
    try:
        return path.value
    finally:
        ctypes.windll.ole32.CoTaskMemFree(path)


def _save_link(path):
    """Write a .lnk file through the Windows shell's own COM interface.

    PowerShell could do this in three lines, but not under Smart App Control.
    """
    import ctypes
    from ctypes import wintypes

    def call(obj, index, *args):
        """Call the method at a position in a COM object's method table."""
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        types = [t for t, _ in args]
        method = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])
        method(obj, *[value for _, value in args])

    text, pointer = wintypes.LPCWSTR, ctypes.c_void_p
    ole32 = ctypes.OleDLL("ole32")
    ole32.CoInitialize(None)
    link, file = ctypes.c_void_p(), ctypes.c_void_p()
    ole32.CoCreateInstance(_guid("00021401-0000-0000-C000-000000000046"), None, 1,
                           _guid("000214F9-0000-0000-C000-000000000046"), ctypes.byref(link))
    call(link, 20, (text, str(ROOT / "venv" / "Scripts" / "pythonw.exe")))  # SetPath
    call(link, 11, (text, "launch.py --background"))  # SetArguments
    call(link, 9, (text, str(ROOT)))  # SetWorkingDirectory
    call(link, 7, (text, "Local Media Downloader"))  # SetDescription
    call(link, 17, (text, str(ROOT / "assets" / "icon.ico")), (ctypes.c_int, 0))  # SetIconLocation
    iid_file = _guid("0000010B-0000-0000-C000-000000000046")
    call(link, 0, (pointer, ctypes.addressof(iid_file)), (pointer, ctypes.addressof(file)))  # QueryInterface
    call(file, 6, (text, path), (wintypes.BOOL, True))  # Save
    call(file, 2)  # Release
    call(link, 2)
