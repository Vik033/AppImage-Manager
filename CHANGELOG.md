# Changelog

## 0.2.0 - 2026-12-16

- "Check for updates" also looks for a newer AppImage Manager; for the `.deb` it downloads the package, verifies the
  SHA-256 fingerprint and opens it in the software center
- "Run once without installing" is now a clearly visible button
- Social preview image (`data/social-preview.png`), release notes are taken from this file
- Snap build check on GitHub (`.github/workflows/snap.yml`)

## 0.1.0 - 2026-12-16

First release.

- Install, edit, move, update and uninstall AppImages from a simple GTK 4 / libadwaita app
- Reads name and icon without running the file; DwarFS files via an optional, confirmed step
- Finds menu entries you made by hand and AppImages without a menu entry
- Update check on request (zsync / GitHub releases information), verified downloads
- Help for Electron apps that Ubuntu would not start (`--no-sandbox`)
- Light, dark or system theme; English and German
- Open AppImages by double-click (optional default program), run once without installing
- Warns about the FUSE 2 library older AppImages need, with the install command for your system
- `.deb` package, user-level install script, AppStream metadata, snap draft
