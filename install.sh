#!/usr/bin/env bash
# Installs Cachy Atlas in your home folder. No root needed.
#   ./install.sh            install or update
#   ./install.sh --remove   undo the installation (keeps this repository)
set -euo pipefail

repo="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
command="$HOME/.local/bin/atlas"
launcher="$data/applications/cachy-atlas.desktop"
icon="$data/icons/hicolor/scalable/apps/cachyatlas.svg"

refresh_menu() { if command -v kbuildsycoca6 >/dev/null; then kbuildsycoca6 >/dev/null 2>&1 || true; fi; }

if [[ -e "$command" || -L "$command" ]] && [[ "$(readlink -f "$command")" != "$repo/atlas" ]]; then
	echo "Another file already exists at $command. Nothing was changed." >&2
	exit 1
fi

if [[ "${1:-}" == "--remove" ]]; then
	rm -f "$command" "$launcher" "$icon" "${XDG_CACHE_HOME:-$HOME/.cache}/cachy-atlas/map.html"
	refresh_menu
	echo "Cachy Atlas removed. The repository is still at $repo."
	exit 0
fi

mkdir -p "$(dirname "$command")" "$(dirname "$launcher")" "$(dirname "$icon")"
ln -sfn "$repo/atlas" "$command"
cp "$repo/cachyatlas.svg" "$icon"
# The icon uses its full path: a running Plasma session does not notice new icon folders.
cat >"$launcher" <<EOF
[Desktop Entry]
Type=Application
Name=Cachy Atlas
GenericName=Map of installed programs
Comment=See what is installed, who installed it and how much space it takes
Exec=$command --map
Icon=$icon
Terminal=false
StartupNotify=false
Categories=System;
Keywords=map;programs;packages;installed;pacman;
EOF
refresh_menu
echo "Done. Look for \"Cachy Atlas\" in the menu, or run: atlas"
