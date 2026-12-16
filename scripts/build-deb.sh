#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
# Builds dist/appimage-manager_<version>_all.deb  (needs: dpkg-deb; fakeroot is optional)
# The package puts the app, its menu entry and its icon into the system folders, so it shows up in
# every application menu (GNOME, KDE, Xfce, ...) right after installing it.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
version="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$root/appimage_manager/__init__.py")"
[[ -n "$version" ]] || { echo "Could not read the version" >&2; exit 1; }
app_id="io.github.vik033.AppImageManager"
name="appimage-manager"
out="${DIST_DIR:-$root/dist}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
pkg="$work/${name}_${version}_all"

install -d "$pkg/DEBIAN" "$pkg/usr/bin" "$pkg/usr/lib/python3/dist-packages" \
  "$pkg/usr/share/applications" "$pkg/usr/share/metainfo" "$pkg/usr/share/doc/$name" \
  "$pkg/usr/share/icons/hicolor/scalable/apps"

cp -r "$root/appimage_manager" "$pkg/usr/lib/python3/dist-packages/"
find "$pkg" -name __pycache__ -prune -exec rm -rf {} +

cat > "$pkg/usr/bin/$name" <<'LAUNCHER'
#!/usr/bin/python3
import sys

from appimage_manager.__main__ import main

sys.exit(main())
LAUNCHER
chmod 755 "$pkg/usr/bin/$name"

install -m 644 "$root/data/$app_id.desktop" "$pkg/usr/share/applications/$app_id.desktop"
install -m 644 "$root/data/$app_id.metainfo.xml" "$pkg/usr/share/metainfo/$app_id.metainfo.xml"
install -m 644 "$root/data/icons/hicolor/scalable/apps/$app_id.svg" "$pkg/usr/share/icons/hicolor/scalable/apps/$app_id.svg"
install -m 644 "$root/README.md" "$pkg/usr/share/doc/$name/README.md"
[[ -f "$root/CHANGELOG.md" ]] && gzip -9n -c "$root/CHANGELOG.md" > "$pkg/usr/share/doc/$name/changelog.gz" && chmod 644 "$pkg/usr/share/doc/$name/changelog.gz"

cat > "$pkg/usr/share/doc/$name/copyright" <<'COPYRIGHT'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: appimage-manager
Source: https://github.com/Vik033/AppImage-Manager

Files: *
Copyright: 2026 Vik033
License: GPL-3+

License: GPL-3+
 This program is free software: you can redistribute it and/or modify
 it under the terms of the GNU General Public License as published by
 the Free Software Foundation, either version 3 of the License, or
 (at your option) any later version.
 .
 This program is distributed in the hope that it will be useful,
 but WITHOUT ANY WARRANTY; without even the implied warranty of
 MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 GNU General Public License for more details.
 .
 On Debian systems, the complete text of the GNU General Public
 License version 3 can be found in "/usr/share/common-licenses/GPL-3".
COPYRIGHT

size="$(du -sk "$pkg/usr" | cut -f1)"
cat > "$pkg/DEBIAN/control" <<CONTROL
Package: $name
Version: $version
Section: utils
Priority: optional
Architecture: all
Installed-Size: $size
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1 (>= 1.5), squashfs-tools, desktop-file-utils, librsvg2-common
Recommends: shared-mime-info, adwaita-icon-theme
Maintainer: Vik033 <Vik033@users.noreply.github.com>
Homepage: https://github.com/Vik033/AppImage-Manager
Description: Install and manage AppImages
 AppImage Manager makes AppImages feel like normal applications. Pick a
 file or drop it into the window, choose where it should live, and it
 appears in the application menu with its name and icon, even if the
 AppImage has never been run before.
 .
 It can also change the name, icon and launch options later, move the
 file, find AppImages without a menu entry, check for updates, and help
 Electron apps that Ubuntu would otherwise refuse to start.
CONTROL

cat > "$pkg/DEBIAN/postinst" <<'POSTINST'
#!/bin/sh
set -e
if [ "$1" = "configure" ] && command -v py3compile >/dev/null 2>&1; then
    py3compile -p appimage-manager || true
fi
exit 0
POSTINST
cat > "$pkg/DEBIAN/prerm" <<'PRERM'
#!/bin/sh
set -e
if command -v py3clean >/dev/null 2>&1; then
    py3clean -p appimage-manager || true
fi
exit 0
PRERM
chmod 755 "$pkg/DEBIAN/postinst" "$pkg/DEBIAN/prerm"

find "$pkg" -type d -exec chmod 755 {} +
find "$pkg/usr" -type f ! -perm /111 -exec chmod 644 {} +

mkdir -p "$out"
deb="$out/${name}_${version}_all.deb"
dpkg-deb --build --root-owner-group -Zxz "$pkg" "$deb" >/dev/null
echo "Built $deb ($(du -h "$deb" | cut -f1))"
