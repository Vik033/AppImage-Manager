# AppImage Manager

Install and manage [AppImages](https://appimage.org/) with a simple GTK 4 / libadwaita app.
Pick a file (or drop it into the window), choose where it should live, and it appears in your
application menu with name and icon, even if the AppImage has never been run before.

<p align="center">
  <img src="data/screenshots/03-installed.png" width="46%" alt="Installed apps">
  <img src="data/screenshots/02-install.png" width="46%" alt="Install an AppImage">
</p>

## Features

- **Install**: choose an AppImage, a folder (default `~/Applications`), name and icon. The file is moved or
  copied, made executable and added to the application menu.
- **Reads the AppImage without running it**: name, version, categories and icon come from the file itself
  (SquashFS via `unsquashfs`). For newer DwarFS images an optional button lets the AppImage's own extractor
  read them, after you confirmed.
- **Icons**: use the one from the AppImage, your own image, or none; change it later.
- **Manage later**: rename, change icon, edit launch options (e.g. `--no-sandbox`), move the AppImage to
  another folder, or uninstall (removes file, menu entry and icon).
- **Finds existing entries**: menu entries you made by hand (marked *External*) and AppImages that have no
  menu entry yet ("Not in the menu"). Entries are only changed when you save an edit, and then only the keys
  you changed; comments, actions and other keys are kept.
- **Electron apps**: on Ubuntu 24.04+ their sandbox is blocked, so they often do not start from the menu. The
  app detects them, offers `--no-sandbox`, warns about entries that will not start, and explains it when an
  app dies right after you start it from the app.
- Drag & drop, `Ctrl+O` / `Ctrl+Q`, English and German (☰ menu → Language; English is the default).

## Install

Needs Python 3.10+, `python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1` (libadwaita 1.5+) and `squashfs-tools`.

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 squashfs-tools desktop-file-utils
git clone https://github.com/Vik033/AppImage-Manager.git
cd AppImage-Manager
python3 -m appimage_manager [file.AppImage]
scripts/install-dev-launcher.sh          # optional: add it to your application menu
```

A snap is planned; the draft is in [`snap/`](snap/) and the plan in [`docs/PUBLISHING.md`](docs/PUBLISHING.md).
It is not built or tested yet.

## How it works

| What | Where |
|---|---|
| AppImage file | the folder you choose, default `~/Applications` |
| Menu entry | `~/.local/share/applications/appimage-<name>.desktop` |
| Icon copy | `~/.local/share/appimage-installer/icons/` |
| Settings | `~/.config/appimage-installer/settings.json` |

Entries created or edited by the app carry `X-AppImageInstaller-Managed=true`. The folder and key names keep
the project's former name (*AppImage Installer*) so that existing installations keep working.
The list shows every menu entry whose `Exec=` starts an `.AppImage`. Icons the app did not create are never
deleted, and deleting an AppImage only ever touches regular `*.AppImage` files.

## Development

```bash
python3 -m pytest                                     # ~90 tests, never touch your real home folder
python3 scripts/make_screenshots.py data/screenshots  # re-create the screenshots
appstreamcli validate --no-net data/io.github.vik033.AppImageManager.metainfo.xml
```

The core (`appimage.py`, `desktop.py`, `installer.py`) has no GTK dependency; `ui.py`, `ui_common.py` and
`edit_dialog.py` are the interface. New user-visible texts need a German translation in `i18n.py`
(a test checks this).

## Known limits

- Reading DwarFS AppImages needs your confirmation because it runs the file's built-in extractor.
- Sandbox detection covers Electron; Qt WebEngine and CEF apps are not handled yet.
- If an app fails to start from the application menu, the menu cannot show an error (the desktop starts the
  app directly). Use the ⚠ warning in the list or start it with the *Open* button.

## License

[GPL-3.0-or-later](LICENSE). Copyright © 2026 Vik033.
