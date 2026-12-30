#!/bin/bash
# Double-click on a Mac, or run from a terminal on Linux. See launch.py.
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

fail() {
    echo
    echo "$1"
    read -r -p "Press Return to close."
    exit 1
}

for candidate in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if "$candidate" -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then
        "$candidate" launch.py "$@" || fail "LMD stopped unexpectedly. Details are above."
        exit 0
    fi
done
fail "Python 3.10 or newer is required (Mac: brew install python)."
