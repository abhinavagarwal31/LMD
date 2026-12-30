#!/bin/bash
# Double-click on a Mac, or run from a terminal on Linux.
# Finds or installs Python; launch.py does the rest.
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

fail() {
    echo
    echo "$1"
    read -r -p "Press Return to close."
    exit 1
}

find_python() {
    hash -r  # forget where python3 was before an install
    for PYTHON in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
        "$PYTHON" -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>/dev/null && return
    done
    return 1
}

install_python() {
    for BREW in brew /opt/homebrew/bin/brew /usr/local/bin/brew; do
        command -v "$BREW" >/dev/null && break
        BREW=""
    done
    [ -n "$BREW" ] || command -v apt-get >/dev/null || return 1
    case " $* " in
        *" --yes "*) ANSWER=y ;;
        *) read -r -p "Install it now? (Y/N) " ANSWER ;;
    esac
    [[ "$ANSWER" == [Yy]* ]] || return 1
    if [ -n "$BREW" ]; then
        "$BREW" install python
    else
        sudo apt-get update && sudo apt-get install -y python3 python3-venv
    fi
}

if ! find_python; then
    echo "LMD needs Python 3.11 or newer, and it isn't installed."
    install_python "$@"
    find_python || fail "Install Python 3.11 or newer from https://www.python.org/downloads/ and start LMD again."
fi
"$PYTHON" launch.py "$@" || fail "LMD stopped unexpectedly. Details are above."
