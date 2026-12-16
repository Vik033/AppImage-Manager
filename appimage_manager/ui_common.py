# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Helpers shared by the windows and dialogs."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import installer, paths  # noqa: E402
from .i18n import _  # noqa: E402

GENERIC_ICON = installer.GENERIC_ICON

CSS = """
.drop-hover { background-color: alpha(@accent_bg_color, 0.12); }
.icon-frame { border-radius: 12px; }
"""


def run_async(func: Callable, on_done: Callable[[object, Exception | None], None]) -> None:
    """Run ``func`` in a thread, deliver ``(result, error)`` on the main loop."""
    def worker():
        try:
            result, error = func(), None
        except Exception as exc:  # noqa: BLE001 - reported to the user
            result, error = None, exc
        GLib.idle_add(lambda: (on_done(result, error), False)[1])
    threading.Thread(target=worker, daemon=True).start()


def set_icon(image: Gtk.Image, icon: Path | str | None, size: int) -> None:
    """Show an icon at a fixed size.

    ``icon`` is a file path (PNG/SVG/XPM), a theme icon name, or ``None`` for
    the generic application icon.
    """
    text = str(icon) if icon else ""
    if text.startswith("/") and Path(text).is_file():
        paintable = Gtk.IconPaintable.new_for_file(
            Gio.File.new_for_path(text), size, image.get_scale_factor() or 1)
        image.set_from_paintable(paintable)
    else:
        image.set_from_icon_name(text if text and not text.startswith("/") else GENERIC_ICON)
    image.set_pixel_size(size)


def copy_to_clipboard(text: str) -> None:
    display = Gdk.Display.get_default()
    if display is not None:
        display.get_clipboard().set(text)


def pretty_path(path: Path) -> str:
    home = paths.real_home()
    try:
        return "~/" + str(path.relative_to(home)) if path != home else "~"
    except ValueError:
        return str(path)


def make_filter(name: str, patterns: list[str], *, mime: list[str] | None = None) -> Gtk.FileFilter:
    f = Gtk.FileFilter(name=name)
    for p in patterns:
        f.add_pattern(p)
    for m in mime or []:
        f.add_mime_type(m)
    return f


def pick_file(parent: Gtk.Window, title: str, filters: list[Gtk.FileFilter],
              callback: Callable[[Path], None], folder: Path | None = None,
              on_cancel: Callable[[], None] | None = None) -> None:
    dialog = Gtk.FileDialog(title=title)
    store = Gio.ListStore.new(Gtk.FileFilter)
    for f in filters:
        store.append(f)
    dialog.set_filters(store)
    if filters:
        dialog.set_default_filter(filters[0])
    if folder and folder.is_dir():
        dialog.set_initial_folder(Gio.File.new_for_path(str(folder)))

    def done(dlg, result):
        try:
            gfile = dlg.open_finish(result)
        except GLib.Error:
            gfile = None  # dismissed
        if gfile and gfile.get_path():
            callback(Path(gfile.get_path()))
        elif on_cancel:
            on_cancel()

    dialog.open(parent, None, done)


def pick_folder(parent: Gtk.Window, title: str, current: Path | None,
                callback: Callable[[Path], None]) -> None:
    dialog = Gtk.FileDialog(title=title)
    if current and current.is_dir():
        dialog.set_initial_folder(Gio.File.new_for_path(str(current)))

    def done(dlg, result):
        try:
            gfile = dlg.select_folder_finish(result)
        except GLib.Error:
            return
        if gfile and gfile.get_path():
            callback(Path(gfile.get_path()))

    dialog.select_folder(parent, None, done)


def alert(parent: Gtk.Widget, heading: str, body: str,
          responses: list[tuple[str, str, Adw.ResponseAppearance]] | None = None,
          on_response: Callable[[str], None] | None = None) -> None:
    dialog = Adw.AlertDialog.new(heading, body)
    dialog.add_response("cancel", _("Cancel") if responses else _("OK"))
    for rid, label, appearance in responses or []:
        dialog.add_response(rid, label)
        dialog.set_response_appearance(rid, appearance)
    dialog.set_default_response("cancel")
    dialog.set_close_response("cancel")
    if on_response:
        dialog.choose(parent, None, lambda d, r: on_response(d.choose_finish(r)))
    else:
        dialog.present(parent)


class IconChooser:
    """Combo row to pick where an icon comes from (+ file chooser for custom).

    Modes: ``keep`` (leave as is), ``bundled`` (from the AppImage), ``none``
    (generic icon), ``custom`` (user's image). ``on_change`` is called whenever
    the effective choice changes so the owner can refresh its preview.
    """

    def __init__(self, window: Gtk.Window, on_change: Callable[[], None]):
        self.window, self.on_change = window, on_change
        self.modes: list[str] = []
        self.custom_icon: Path | None = None
        self._prev = 0
        self._updating = False
        self.row = Adw.ComboRow(title=_("Icon"), use_markup=False)
        self.button = Gtk.Button(icon_name="document-open-symbolic", valign=Gtk.Align.CENTER,
                                 css_classes=["flat"], tooltip_text=_("Choose…"), visible=False)
        self.row.add_suffix(self.button)
        self.row.connect("notify::selected", self._on_selected)
        self.button.connect("clicked", lambda *_args: self._pick(revert=False))

    @property
    def mode(self) -> str:
        idx = self.row.get_selected()
        return self.modes[idx] if idx < len(self.modes) else "none"

    def set_modes(self, modes: list[str]) -> None:
        labels = {"keep": _("Keep current"), "bundled": _("From the AppImage"),
                  "none": _("Default icon"), "custom": _("Custom image…")}
        self._updating = True
        self.modes, self.custom_icon, self._prev = modes, None, 0
        self.row.set_model(Gtk.StringList.new([labels[m] for m in modes]))
        self.row.set_selected(0)
        self._updating = False
        self._sync(notify=False)

    def _sync(self, notify: bool = True) -> None:
        custom = self.mode == "custom"
        self.button.set_visible(custom)
        self.row.set_subtitle(self.custom_icon.name if custom and self.custom_icon else "")
        if notify:
            self.on_change()

    def _on_selected(self, *_args) -> None:
        if self._updating:
            return
        if self.mode == "custom" and self.custom_icon is None:
            self._pick(revert=True)
            return
        self._prev = self.row.get_selected()
        self._sync()

    def _revert(self) -> None:
        self._updating = True
        self.row.set_selected(self._prev)
        self._updating = False
        self._sync()

    def _pick(self, revert: bool) -> None:
        def picked(path: Path) -> None:
            if not installer.icon_extension(path):
                alert(self.window, _("Choose icon image"),
                      _("The chosen icon is not a valid PNG, SVG or XPM image."))
                if revert:
                    self._revert()
                return
            self.custom_icon = path
            self._prev = self.row.get_selected()
            self._sync()

        filters = [make_filter(_("Images"), ["*.png", "*.svg", "*.xpm"], mime=["image/png", "image/svg+xml"])]
        pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
        pick_file(self.window, _("Choose icon image"), filters, picked,
                  Path(pictures) if pictures else None,
                  on_cancel=self._revert if revert else None)
