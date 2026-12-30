#!/bin/bash
# Double-click to start. Sets itself up on first run and keeps yt-dlp fresh,
# because sites change often and old versions stop working.
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

PY=venv/bin/python
INSTALLED=venv/.lmd-installed   # touched after installing requirements.txt
UPDATED=venv/.lmd-updated       # touched after each yt-dlp update

fail() {
    echo
    echo "ERROR: $1"
    read -r -p "Press Return to close."
    exit 1
}

if ! "$PY" -c "" 2>/dev/null; then
    for candidate in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
        if "$candidate" -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then
            BASE="$candidate"
            break
        fi
    done
    [ -n "$BASE" ] || fail "Python 3.10 or newer is required (brew install python)."
    echo "First run: setting up. This can take a few minutes."
    "$BASE" -m venv --clear venv || fail "Could not create the virtual environment."
fi

if [ ! -f "$INSTALLED" ] || [ requirements.txt -nt "$INSTALLED" ]; then
    echo "Installing dependencies..."
    "$PY" -m pip install --quiet --disable-pip-version-check -r requirements.txt \
        || fail "Could not install dependencies. Check your internet connection."
    touch "$INSTALLED" "$UPDATED"
elif [ -z "$(find "$UPDATED" -mtime -7 2>/dev/null)" ]; then
    echo "Checking for a newer yt-dlp..."
    if "$PY" -m pip install --quiet --disable-pip-version-check --upgrade "yt-dlp[default,deno]"; then
        touch "$UPDATED"
    else
        echo "Update failed; continuing with the installed version."
    fi
fi

"$PY" main.py || fail "The app stopped unexpectedly. Details are above."
