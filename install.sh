#!/bin/bash
# Installs or updates LMD on Mac and Linux. Paste into a terminal:
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/abhinavagarwal31/LMD/main/install.sh)"
#
# The test runs set LMD_BRANCH, LMD_YES (don't ask) and LMD_NO_START.
main() {
    set -e
    local branch="${LMD_BRANCH:-main}" folder options=(--setup-only --shortcuts)
    if [ "$(uname)" = Darwin ]; then
        folder="$HOME/Library/Application Support/LMD"
    else
        folder="${XDG_DATA_HOME:-$HOME/.local/share}/LMD"
    fi
    [ -z "$LMD_YES" ] || options+=(--yes)

    echo "Downloading LMD..."
    mkdir -p "$folder"
    curl -fsSL "https://github.com/abhinavagarwal31/LMD/archive/refs/heads/$branch.tar.gz" -o "$folder/.download.tar.gz"
    rm -rf "$folder/lmd" "$folder/assets"  # an update may have dropped files
    tar -xzf "$folder/.download.tar.gz" -C "$folder" --strip-components 1
    rm "$folder/.download.tar.gz"
    "$folder/LMD.command" "${options[@]}"

    echo
    if [ "$(uname)" = Darwin ]; then
        echo "LMD is installed. Open it from Spotlight: press Command-Space and type LMD."
        [ -n "$LMD_NO_START" ] || open "$HOME/Applications/LMD.app"
    else
        echo "LMD is installed. Open it from your applications menu."
    fi
}
main
