#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Render the screenshots for the README and the store listing.

    python3 scripts/make_screenshots.py data/screenshots

Runs the real app against a throw-away HOME with invented demo apps (nothing of
the user's data is read or written) and saves the window content as PNG files
using GTK's own renderer, so no compositor access or screenshot tool is needed.
Needs ``mksquashfs`` (package ``squashfs-tools``) to build the demo AppImage.
"""

import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "data" / "screenshots").resolve()
OUT.mkdir(parents=True, exist_ok=True)

WORK = Path(tempfile.mkdtemp(prefix="appimage-manager-shots-"))
HOME = WORK / "home"
HOME.mkdir()
os.environ.update(HOME=str(HOME), XDG_DATA_HOME=str(HOME / ".local/share"),
                  XDG_CONFIG_HOME=str(HOME / ".config"), LANG="en_US.UTF-8")
os.environ.pop("SNAP_REAL_HOME", None)
sys.path.insert(0, str(ROOT))

# --- invented demo apps (original artwork, no real products) ------------------------------

DEMO = [  # name, version, size in MB, colour, shape
    ("Photo Studio", "4.2.1", 214, ("#9141ac", "#613583"), "circle"),
    ("Quick Notes", "2.0.5", 96, ("#f5c211", "#e5a50a"), "lines"),
    ("Code Forge", "1.18.0", 148, ("#33b3a6", "#1b7f75"), "brackets"),
    ("Music Box", "3.1.0", 72, ("#e66100", "#c64600"), "note"),
]
LOOSE = ("Sketchpad", 58)


def icon_svg(colors, shape):
    glyph = {
        "circle": '<circle cx="64" cy="64" r="26" fill="none" stroke="#fff" stroke-width="9"/>',
        "lines": '<path d="M38 46h52M38 64h52M38 82h32" stroke="#fff" stroke-width="9" stroke-linecap="round"/>',
        "brackets": '<path d="M54 40 34 64l20 24M74 40l20 24-20 24" fill="none" stroke="#fff" '
                    'stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>',
        "note": '<path d="M52 86V42l34-8v44" fill="none" stroke="#fff" stroke-width="9" stroke-linejoin="round"/>'
                '<circle cx="44" cy="88" r="10" fill="#fff"/><circle cx="78" cy="80" r="10" fill="#fff"/>',
    }[shape]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">'
            f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{colors[0]}"/>'
            f'<stop offset="1" stop-color="{colors[1]}"/></linearGradient></defs>'
            f'<rect x="8" y="8" width="112" height="112" rx="26" fill="url(#g)"/>{glyph}</svg>')


def fake_appimage(path: Path, mb: int) -> None:
    path.write_bytes(b"\x7fELF" + b"\0" * 64)
    with open(path, "r+b") as fh:
        fh.truncate(mb * 1024 * 1024)  # sparse: only the size matters for the list
    path.chmod(0o755)


def real_appimage(path: Path, name: str, colors, shape) -> None:
    """A structurally real AppImage (ELF runtime + SquashFS) so the install form has data."""
    app = WORK / "appdir"
    (app / "usr/share/applications").mkdir(parents=True)
    desktop = (f"[Desktop Entry]\nType=Application\nName={name}\nComment=A demo application\n"
               f"Exec=AppRun %U\nIcon=demo\nCategories=Graphics;\nX-AppImage-Version=5.0.0\n")
    (app / "usr/share/applications/demo.desktop").write_text(desktop)
    (app / "demo.desktop").symlink_to("usr/share/applications/demo.desktop")
    (app / "demo.svg").write_text(icon_svg(colors, shape))
    elf = Path(shutil.which("true")).resolve().read_bytes()
    shoff = struct.unpack_from("<Q", elf, 0x28)[0]
    shentsize, shnum = struct.unpack_from("<HH", elf, 0x3A)
    runtime = bytearray(elf[: shoff + shentsize * shnum])
    runtime[8:11] = b"AI\x02"
    squash = WORK / "demo.squashfs"
    subprocess.run(["mksquashfs", str(app), str(squash), "-noappend", "-quiet", "-no-progress"],
                   check=True, stdout=subprocess.DEVNULL)
    path.write_bytes(bytes(runtime) + squash.read_bytes())
    path.chmod(0o755)


apps_dir = HOME / ".local/share/applications"
apps_dir.mkdir(parents=True)
icons = HOME / ".local/share/appimage-installer/icons"
icons.mkdir(parents=True)
bin_dir = HOME / "Applications"
bin_dir.mkdir()
for name, version, mb, colors, shape in DEMO:
    slug = name.lower().replace(" ", "-")
    fake_appimage(bin_dir / f"{name.replace(' ', '')}-{version}.AppImage", mb)
    (icons / f"appimage-{slug}.svg").write_text(icon_svg(colors, shape))
    path = bin_dir / f"{name.replace(' ', '')}-{version}.AppImage"
    (apps_dir / f"appimage-{slug}.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nVersion=1.0\nName={name}\nExec=\"{path}\" %U\n"
        f"Icon={icons / f'appimage-{slug}.svg'}\nTerminal=false\nX-AppImage-Version={version}\n"
        f"X-AppImageInstaller-Managed=true\nX-AppImageInstaller-Path={path}\n"
        f"X-AppImageInstaller-Icon={icons / f'appimage-{slug}.svg'}\n")
fake_appimage(bin_dir / f"{LOOSE[0]}-1.0.AppImage", LOOSE[1])
download = WORK / "Downloads"
download.mkdir()
real_appimage(download / "Pixel-Painter-5.0.0-x86_64.AppImage", "Pixel Painter", ("#3584e4", "#1a5fb4"), "circle")

# --- drive the real app -----------------------------------------------------------------------

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk  # noqa: E402

from appimage_manager import i18n, installer, ui  # noqa: E402
from appimage_manager.edit_dialog import EditDialog  # noqa: E402

i18n.set_language("en")
installer.sandbox_restricted = lambda *a: False  # no warning icons in the store screenshots


def snap(widget, filename):
    w, h = widget.get_width(), widget.get_height()
    node = Gtk.Snapshot()
    bg = Gdk.RGBA()
    bg.parse("#fafafb")
    rect = Graphene.Rect()
    rect.init(0, 0, w, h)
    node.append_color(bg, rect)
    Gtk.WidgetPaintable.new(widget).snapshot(node, w, h)
    widget.get_native().get_renderer().render_texture(node.to_node(), None).save_to_png(str(OUT / filename))
    print("saved", OUT / filename, f"({w}x{h})")


app = ui.Application()
app.set_flags(app.get_flags() | Gio.ApplicationFlags.NON_UNIQUE)
state = {}


def steps():
    win = app.props.active_window
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
    win.set_default_size(640, 720)
    yield 1500, lambda: snap(win.get_content(), "01-start.png")
    yield 1500, lambda: win.open_file(download / "Pixel-Painter-5.0.0-x86_64.AppImage")
    yield 300, lambda: win.install_view.name_row.select_region(0, 0)  # no highlighted text in the picture
    yield 600, lambda: snap(win.get_content(), "02-install.png")
    yield 300, lambda: win.install_view.reset()
    yield 500, lambda: win.stack.set_visible_child_name("installed")
    yield 1500, lambda: snap(win.get_content(), "03-installed.png")

    def open_edit():
        a = next(x for x in installer.list_installed() if x.name == "Photo Studio")
        state["dialog"] = EditDialog(win, a)
        state["dialog"].present(win)
    yield 800, open_edit
    yield 1200, lambda: snap(state["dialog"].get_child(), "04-edit.png")
    yield 200, lambda: state["dialog"].force_close()
    yield 200, app.quit


generator = steps()


def advance():
    try:
        delay, fn = next(generator)
    except StopIteration:
        return False

    def run():
        fn()
        GLib.timeout_add(delay, advance)
        return False
    GLib.idle_add(run)
    return False


app.connect("activate", lambda a: GLib.timeout_add(500, advance))
app.run([])
shutil.rmtree(WORK, ignore_errors=True)
