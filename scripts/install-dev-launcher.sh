#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
# Adds AppImage Manager (run straight from this checkout) to your app menu.
# Remove again with:  scripts/install-dev-launcher.sh --remove
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
target="${XDG_DATA_HOME:-$HOME/.local/share}/applications/io.github.vik033.AppImageManager.desktop"

if [[ "${1:-}" == "--remove" ]]; then
  rm -f "$target"
  update-desktop-database -q "$(dirname "$target")" 2>/dev/null || true
  echo "Removed $target"; exit 0
fi

mkdir -p "$(dirname "$target")"
sed -e "s|^Exec=.*|Exec=env PYTHONPATH=\"$root\" python3 -m appimage_manager %f|" \
    -e "s|^Icon=.*|Icon=$root/data/icons/hicolor/scalable/apps/io.github.vik033.AppImageManager.svg|" \
    "$root/data/io.github.vik033.AppImageManager.desktop" > "$target"
update-desktop-database -q "$(dirname "$target")" 2>/dev/null || true
echo "Installed launcher: $target"
