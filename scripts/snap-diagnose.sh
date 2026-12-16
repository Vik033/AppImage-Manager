#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
# Prints what is inside the installed snap and what the app sees, to find out why it does not start.
snap_dir=/snap/appimage-manager/current
echo "--- GTK / libadwaita typelibs inside the snap"
find "$snap_dir" \( -name 'Gtk-4.0.typelib' -o -name 'Adw-1.typelib' \) 2>/dev/null | head -4
echo "--- girepository folders"
ls -d "$snap_dir"/usr/lib/*/girepository-1.0 2>&1 | head -3
echo "--- environment the app starts with"
snap run --shell appimage-manager -c 'env | grep -E "^(SNAP_LAUNCHER_ARCH_TRIPLET|GI_TYPELIB_PATH|LD_LIBRARY_PATH|PYTHONPATH|GSETTINGS_SCHEMA_DIR)=" | cut -c1-260' 2>&1 | head -8
echo "--- can Python load GTK 4 and libadwaita there?"
snap run --shell appimage-manager -c 'cd /tmp && python3 -c "
import gi
gi.require_version(\"Gtk\", \"4.0\"); gi.require_version(\"Adw\", \"1\")
from gi.repository import Gtk, Adw
print(\"ok: GTK\", Gtk.get_minor_version(), \"libadwaita\", Adw.MINOR_VERSION)"' 2>&1 | tail -4
