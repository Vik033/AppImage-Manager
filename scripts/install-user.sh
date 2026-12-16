#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
# Installs AppImage Manager for the current user only - no sudo, works on any Linux desktop.
# It adds the app to your application menu (GNOME, KDE, Xfce, Cinnamon, ...).
#
#   bash scripts/install-user.sh              install (or update)
#   bash scripts/install-user.sh --uninstall  remove it again
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
app_id="io.github.vik033.AppImageManager"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
app_dir="$data/appimage-manager"
bin="$HOME/.local/bin/appimage-manager"
desktop_file="$data/applications/$app_id.desktop"
icon_file="$data/icons/hicolor/scalable/apps/$app_id.svg"
meta_file="$data/metainfo/$app_id.metainfo.xml"

refresh() {
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q "$data/applications" || true
  command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t -f "$data/icons/hicolor" 2>/dev/null || true
}

if [[ "${1:-}" == "--uninstall" ]]; then
  rm -rf "$app_dir"
  rm -f "$bin" "$desktop_file" "$icon_file" "$meta_file"
  refresh
  echo "AppImage Manager was removed."
  echo "Your settings and the apps you installed with it were not touched."
  exit 0
fi

# --- is everything it needs available? -------------------------------------------------------
if ! python3 -c "
import gi
gi.require_version('Gtk', '4.0'); gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw
assert Adw.MINOR_VERSION >= 5 or Adw.MAJOR_VERSION > 1
" >/dev/null 2>&1; then
  cat >&2 <<'MSG'
Some of the programs AppImage Manager needs are missing (Python 3 with GTK 4 and libadwaita 1.5 or newer).
Install them first, then run this script again:

  Ubuntu / Debian / Linux Mint:  sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 squashfs-tools
  Fedora:                        sudo dnf install python3-gobject gtk4 libadwaita squashfs-tools
  Arch / Manjaro:                sudo pacman -S python-gobject gtk4 libadwaita squashfs-tools
  openSUSE:                      sudo zypper install python3-gobject typelib-1_0-Gtk-4_0 typelib-1_0-Adw-1 squashfs
MSG
  exit 1
fi
command -v unsquashfs >/dev/null 2>&1 || echo "Note: 'squashfs-tools' is not installed; names and icons cannot be read from AppImages until you install it."

# --- install ----------------------------------------------------------------------------------------
rm -rf "$app_dir"
install -d "$app_dir" "$(dirname "$bin")" "$(dirname "$desktop_file")" "$(dirname "$icon_file")" "$(dirname "$meta_file")"
cp -r "$root/appimage_manager" "$app_dir/"
find "$app_dir" -name __pycache__ -prune -exec rm -rf {} +

cat > "$bin" <<LAUNCHER
#!/bin/sh
PYTHONPATH="$app_dir\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m appimage_manager "\$@"
LAUNCHER
chmod 755 "$bin"

# the menu entry starts the launcher by its full path, so it works even if ~/.local/bin is not in PATH
sed -e "s|^Exec=.*|Exec=\"$bin\" %f|" "$root/data/$app_id.desktop" > "$desktop_file"
install -m 644 "$root/data/icons/hicolor/scalable/apps/$app_id.svg" "$icon_file"
install -m 644 "$root/data/$app_id.metainfo.xml" "$meta_file"
refresh

echo "AppImage Manager is installed. Look for it in your application menu."
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "(To start it from a terminal as well: add ~/.local/bin to your PATH.)";; esac
