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


def create(python):
    """Add the icons. `python` is the one in our virtual environment."""
    if sys.platform == "win32":
        _create_windows()
    elif sys.platform == "darwin":
        _create_mac(python)
    else:
        _create_linux()


# The window has to belong to LMD.app, or the Dock shows it as a second app called
# Python. So the app contains a copy of Python's small starter program, and becomes it.
MAC_ID = "local.lmd.launcher"
MAC_LAUNCHER = r"""#!/bin/bash
PROJECT=@PROJECT@
export LMD_APP=@APP@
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
if ! ./LMD.command --setup-only </dev/null >"$LOG" 2>&1; then
    alert "$(tail -n 8 "$LOG")"
    exit 1
fi
export LMD_LAUNCHED=1
[ -z "$1" ] || export LMD_UPDATE_RESULT="$1"
export __PYVENV_LAUNCHER__="$PROJECT/venv/bin/python"
exec "$LMD_APP/Contents/MacOS/Python" -m lmd >>"$LOG" 2>&1
"""


def _mac_app():
    return Path.home() / "Applications" / "LMD.app"


def _mac_parts(python):
    """What LMD.app is made of: (settings, launcher script, Python's starter program)."""
    settings = plistlib.dumps({
        "CFBundleName": "LMD",
        "CFBundleDisplayName": "LMD",
        "CFBundleIdentifier": MAC_ID,
        "CFBundleExecutable": "LMD",
        "CFBundleIconFile": "icon",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.1",
        "NSHighResolutionCapable": True,
        "LSArchitecturePriority": ["arm64", "x86_64"],
    })
    launcher = (MAC_LAUNCHER.replace("@PROJECT@", shlex.quote(str(ROOT)))
                .replace("@APP@", shlex.quote(str(_mac_app()))))
    base = subprocess.run([python, "-c", "import sys; print(sys.base_prefix)"],
                          capture_output=True, text=True, check=True).stdout.strip()
    starter = Path(base, "Resources/Python.app/Contents/MacOS/Python")
    if not starter.exists():
        starter = Path(python)  # some Pythons have no such program
    return settings, launcher, starter.resolve()


def _fingerprint(file):
    """Changes when Python is updated, which can remove the files our copy needs."""
    return f"{file} {file.stat().st_size} {file.stat().st_mtime_ns}"


def refresh_mac(python):
    """Rebuild this folder's LMD.app if LMD or Python changed since it was made."""
    contents = _mac_app() / "Contents"
    try:
        launcher = (contents / "MacOS/LMD").read_text(encoding="utf-8")
        if f"\nPROJECT={shlex.quote(str(ROOT))}\n" not in launcher:
            return  # it starts another copy
        settings, new_launcher, starter = _mac_parts(python)
        made_from = contents / "Resources/python.txt"
        current = (launcher == new_launcher and (contents / "Info.plist").read_bytes() == settings
                   and made_from.exists() and made_from.read_text(encoding="utf-8") == _fingerprint(starter))
    except FileNotFoundError:
        return  # there is no app to refresh
    if not current:
        _create_mac(python)


def _create_mac(python):
    """Build LMD.app, which starts this folder's copy, so Spotlight finds it."""
    app = _mac_app()
    if app.exists():
        try:
            ours = plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"] == MAC_ID
        except (OSError, KeyError, plistlib.InvalidFileException):
            ours = False
        if not ours:
            sys.exit(f"ERROR: A different app already exists at {app}. Nothing was changed.")

    def tool(*command):
        subprocess.run(command, check=True, capture_output=True)

    settings, launcher, starter = _mac_parts(python)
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
        (contents / "Info.plist").write_bytes(settings)
        (contents / "Resources/python.txt").write_text(_fingerprint(starter), encoding="utf-8")
        if starter.parent.name == "MacOS":
            shutil.copy(starter, contents / "MacOS/Python")
        else:  # LMD works the same, but its window keeps Python's icon
            (contents / "MacOS/Python").write_text('#!/bin/bash\nexec "$__PYVENV_LAUNCHER__" "$@"\n')
            (contents / "MacOS/Python").chmod(0o755)
        tool("codesign", "--force", "--sign", "-", contents / "MacOS/Python")
        (contents / "MacOS/LMD").write_text(launcher, encoding="utf-8")
        (contents / "MacOS/LMD").chmod(0o755)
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
