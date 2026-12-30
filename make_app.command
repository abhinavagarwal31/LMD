#!/bin/bash
# Creates LMD.app in ~/Applications so the app shows up in Spotlight.
# It only points at this folder: run this again after moving the project.
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"
PROJECT="$PWD"
APP="$HOME/Applications/LMD.app"
ID="local.lmd.launcher"

if [ -e "$APP" ] && [ "$(plutil -extract CFBundleIdentifier raw "$APP/Contents/Info.plist" 2>/dev/null)" != "$ID" ]; then
    echo "A different LMD.app already exists in ~/Applications. Nothing was changed."
    exit 1
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
NEW="$WORK/LMD.app/Contents"
mkdir -p "$NEW/MacOS" "$NEW/Resources" "$WORK/icon.iconset"

for size in 16 32 128 256 512; do
    sips -z $size $size icon.png --out "$WORK/icon.iconset/icon_${size}x${size}.png" >/dev/null
    sips -z $((size * 2)) $((size * 2)) icon.png --out "$WORK/icon.iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$WORK/icon.iconset" -o "$NEW/Resources/icon.icns"

cat > "$NEW/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
    <key>CFBundleName</key><string>LMD</string>
    <key>CFBundleDisplayName</key><string>LMD</string>
    <key>CFBundleIdentifier</key><string>$ID</string>
    <key>CFBundleExecutable</key><string>LMD</string>
    <key>CFBundleIconFile</key><string>icon</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>1.0</string>
    <key>LSUIElement</key><true/>
    <key>LSArchitecturePriority</key><array><string>arm64</string><string>x86_64</string></array>
</dict></plist>
PLIST

{
    echo '#!/bin/bash'
    printf 'PROJECT=%q\n' "$PROJECT"
    cat <<'LAUNCH'
alert() {
    osascript -e 'on run argv' -e 'display alert "LMD could not start" message (item 1 of argv)' -e 'end run' "$1" >/dev/null
}
if [ ! -f "$PROJECT/LMD.command" ]; then
    alert "The project folder is no longer at $PROJECT. Run make_app.command from its new location."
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
LAUNCH
} > "$NEW/MacOS/LMD"
chmod +x "$NEW/MacOS/LMD"
bash -n "$NEW/MacOS/LMD"
codesign --force --sign - "$WORK/LMD.app" 2>/dev/null

mkdir -p "$HOME/Applications"
rm -rf "$APP"
mv "$WORK/LMD.app" "$APP"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"
echo "Created $APP"
