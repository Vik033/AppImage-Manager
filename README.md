# AppImage Manager

**Install AppImages like normal apps. No terminal needed.**

[Deutsche Anleitung](README.de.md) · [Download](https://github.com/Vik033/AppImage-Manager/releases/latest) · [Report a problem](https://github.com/Vik033/AppImage-Manager/issues/new/choose)

<p align="center">
  <img src="data/screenshots/03-installed.png" width="46%" alt="List of installed apps">
  <img src="data/screenshots/02-install.png" width="46%" alt="Installing an AppImage">
</p>

## What is this?

An **AppImage** is an app in a single file, like a `.exe` that needs no installer. The catch: Linux does not
put it in your application menu, and you often have to make the file executable first. **AppImage Manager does
that for you.** Choose the file, click *Install*, and the app shows up in your menu with its name and icon,
even if you have never started it.

## Install AppImage Manager (no terminal needed)

### Ubuntu, Linux Mint, Debian and similar

1. Download the file ending in **`.deb`** from the [Releases page](https://github.com/Vik033/AppImage-Manager/releases/latest).
2. Open your *Downloads* folder and **double-click** the file. Your software center (App Center / Software)
   opens. Click **Install**. If another program opens, right-click the file and choose *Open With → Software Install*.
3. Press the **Super key** (Windows key), type **AppImage Manager** and start it.

That is all. The installer adds the app to **every** menu of your desktop (GNOME, KDE, Xfce, Cinnamon, ...)
and installs everything it needs. To remove it later, uninstall it in your software center like any other app.

<details>
<summary>Prefer the terminal?</summary>

```bash
sudo apt install ./appimage-manager_*_all.deb
```
</details>

### Fedora, Arch, openSUSE and other Linux systems

Download this project (green **Code** button → *Download ZIP*, then extract it), open a terminal in that folder
and run:

```bash
bash scripts/install-user.sh
```

It asks for no password, installs only for you and adds the app to your menu. If something is missing it tells
you exactly which command to run. To remove it again: `bash scripts/install-user.sh --uninstall`.

### Snap Store

A snap is being prepared and is not available yet.

## How to use it

1. **Get an AppImage** from the website of the app you want (look for *Download → AppImage*).
2. **Open AppImage Manager** and click **Choose AppImage…** (or drag the file into the window, or double-click the
   file once you switched on *Open AppImages with this app* in the ☰ menu).
3. Check the name, pick an icon and click **Install**. The app now appears in your menu.

Everything else is in the **Installed** tab: start an app, change its name or icon, move it to another folder,
check for updates, or uninstall it (this removes the file, the menu entry and the icon).

## Features

- **Reads the AppImage without running it**: name, version and icon come from the file itself. For newer
  *DwarFS* files, an optional button lets the file's own extractor read them, after you confirm.
- **Icons**: use the one from the AppImage, your own picture, or none, and change it later.
- **Manage later**: rename, change icon, edit launch options, move the file, uninstall.
- **Update check (only when you click it)**: finds newer versions of AppImages that publish update
  information, downloads them, checks the download and swaps the file. Name, icon and launch options stay.
- **Tells you about its own new versions**: *Check for updates* also asks GitHub whether a newer AppImage Manager
  exists. A bar appears at the top; for the `.deb` version one click downloads the package, checks its SHA-256
  fingerprint and opens it in your software center, where you confirm the installation.
- **Finds what you already have**: menu entries you made by hand (marked *External*) and AppImages that have
  no menu entry yet (*Not in the menu*).
- **Electron apps**: on Ubuntu 24.04+ many of them do not start because the system blocks their sandbox.
  AppImage Manager recognizes them, offers the fix (`--no-sandbox`), warns about entries that will not start and
  explains it if an app closes right after you start it from the app.
- **Double-click to install**: in the ☰ menu, *Open AppImages with this app* makes your file manager open AppImages
  here. (Needs the installed version of AppImage Manager, from the `.deb` or `install-user.sh`.)
- **Run once without installing**: try an AppImage first; the file is made executable and started, nothing is installed.
- **Warns about missing FUSE**: older AppImages cannot start without the FUSE 2 library. AppImage Manager tells you
  before you install, and again if such an app closes right after starting, with the exact command for your system.
- Drag & drop, keyboard shortcuts (`Ctrl+O`, `Ctrl+U`, `Ctrl+Q`), light/dark/system theme, English and German.

## Questions and problems

<details>
<summary><b>An app does not start (or closes right away)</b></summary>

- Start it from AppImage Manager with the ▶ button. If it is an Electron app, a message explains the problem and
  offers **Disable sandbox and start**. You can also switch **Disable sandbox** on in the ✎ edit dialog.
- Starting it from the application menu shows no message (the desktop starts it directly). A **⚠** next to the
  entry in the *Installed* tab tells you it will probably not start.
- Older AppImages need the FUSE 2 library. AppImage Manager warns you about this in the install window and after a
  failed start, with the command for your system (on Ubuntu 24.04 and newer: `sudo apt install libfuse2t64`).
</details>

<details>
<summary><b>Where are my files?</b></summary>

| What | Where |
|---|---|
| The AppImage | the folder you choose, by default `~/Applications` |
| The menu entry | `~/.local/share/applications/` |
| Copies of icons | `~/.local/share/appimage-installer/icons/` |
| Settings (language, theme) | `~/.config/appimage-installer/settings.json` |

The folder names keep the project's former name (*AppImage Installer*) so that existing installations keep working.
</details>

<details>
<summary><b>It says "Not in the menu"</b></summary>

These are AppImages in your folders that have no menu entry yet. Click **Add to menu** and the file stays where it is.
</details>

<details>
<summary><b>What does the update check send?</b></summary>

Only when you choose **Check for updates**: the app contacts the update servers named *inside your AppImages*
(for example github.com), asks GitHub whether a newer AppImage Manager exists, and compares file fingerprints. Nothing else is sent. Downloads happen only when you
click **Update**, over secure connections only, and each download is checked against the fingerprint the server
publishes. AppImages are usually not signed, so only update apps from sources you trust.
</details>

<details>
<summary><b>Is it safe?</b></summary>

AppImage Manager never runs an app while reading its name and icon. The one exception is the optional *Read
details from the app…* button for DwarFS files: it starts the file's own extractor (not the app) and asks you
first. Uninstalling only ever deletes regular `*.AppImage` files, and menu entries or icons that you did not
create with this app are never touched unless you edit them. See also [SECURITY.md](SECURITY.md).
</details>

## For developers

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 squashfs-tools desktop-file-utils gcc
git clone https://github.com/Vik033/AppImage-Manager.git && cd AppImage-Manager
python3 -m appimage_manager              # run from the source folder
python3 -m pytest                        # ~170 tests, they never touch your real home folder
scripts/build-deb.sh                     # builds dist/appimage-manager_<version>_all.deb
python3 scripts/make_screenshots.py      # re-creates the screenshots
python3 scripts/make_social_preview.py   # re-creates the picture GitHub shows when the repository is shared
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Publishing notes (snap, releases): [docs/PUBLISHING.md](docs/PUBLISHING.md).

## License

[GPL-3.0-or-later](LICENSE). Copyright © 2026 Vik033.
