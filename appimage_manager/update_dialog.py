# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Dialog that downloads and installs a newer version of an AppImage."""

from __future__ import annotations

import os
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from . import installer, paths, selfupdate, updates  # noqa: E402
from .i18n import _  # noqa: E402
from .ui_common import alert, run_async  # noqa: E402


class UpdateDialog(Adw.Dialog):
    """Download -> verify -> swap the file. Cancel works until the swap starts."""

    def __init__(self, window, app: installer.InstalledApp, status: updates.UpdateStatus):
        super().__init__(title=_("Update"), content_width=420)
        self.window, self.app, self.status = window, app, status
        self.cancel_event = threading.Event()

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                      margin_top=24, margin_bottom=24, margin_start=24, margin_end=24)
        box.append(Gtk.Label(label=_("Updating {name}…").format(name=app.name), css_classes=["title-3"],
                             wrap=True, justify=Gtk.Justification.CENTER))
        self.progress = Gtk.ProgressBar(show_text=False)
        box.append(self.progress)
        self.cancel_button = Gtk.Button(label=_("Cancel"), halign=Gtk.Align.CENTER, css_classes=["pill"])
        self.cancel_button.connect("clicked", self._on_cancel)
        box.append(self.cancel_button)

        view = Adw.ToolbarView(content=box)
        view.add_top_bar(Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False))
        self.set_child(view)
        self.set_can_close(False)

    def start(self) -> None:
        run_async(self._work, self._done)

    def _on_cancel(self, *_args) -> None:
        self.cancel_event.set()
        self.cancel_button.set_sensitive(False)
        self.cancel_button.set_label(_("Cancelling…"))

    def _work(self) -> installer.InstalledApp:
        def on_progress(fraction: float) -> None:
            GLib.idle_add(lambda: (self.progress.set_fraction(fraction), False)[1])

        new_file = updates.download(self.status.remote, self.app.appimage_path.parent, updates.Client(),
                                    progress=on_progress, cancel=self.cancel_event)
        GLib.idle_add(lambda: (self.cancel_button.set_sensitive(False), False)[1])  # point of no return
        try:
            return installer.replace_appimage(self.app, new_file, self.status.remote.filename)
        finally:
            new_file.unlink(missing_ok=True)  # already moved on success; removes it on failure

    def _done(self, updated, error) -> None:
        self.force_close()
        if error is not None:
            if not (isinstance(error, updates.UpdateError) and self.cancel_event.is_set()):
                alert(self.window, _("Update failed"), _(str(error)))
            return
        self.window.installed_view.update_status.pop(self.app.desktop_file, None)
        self.window.installed_view.refresh()
        self.window.toast(_("{name} was updated").format(name=updated.name))


def open_with_default(window, path: Path) -> None:
    """Hand a downloaded file to the program that handles it (for a .deb: the software center)."""
    def done(launcher, result) -> None:
        try:
            launcher.launch_finish(result)
        except GLib.Error:
            alert(window, _("Could not open the file"),
                  _("The new version was saved as {path}. Open it with your software center to install it.")
                  .format(path=path))

    Gtk.FileLauncher.new(Gio.File.new_for_path(str(path))).launch(window, None, done)


class SelfUpdateDialog(Adw.Dialog):
    """Download the newer AppImage Manager package, verify it, and open it in the software center."""

    def __init__(self, window, release: selfupdate.Release):
        super().__init__(title=_("Update"), content_width=420)
        self.window, self.release = window, release
        self.cancel_event = threading.Event()

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                      margin_top=24, margin_bottom=24, margin_start=24, margin_end=24)
        box.append(Gtk.Label(label=_("Downloading AppImage Manager {version}…").format(version=release.version),
                             css_classes=["title-3"], wrap=True, justify=Gtk.Justification.CENTER))
        self.progress = Gtk.ProgressBar(show_text=False)
        box.append(self.progress)
        self.cancel_button = Gtk.Button(label=_("Cancel"), halign=Gtk.Align.CENTER, css_classes=["pill"])
        self.cancel_button.connect("clicked", self._on_cancel)
        box.append(self.cancel_button)
        view = Adw.ToolbarView(content=box)
        view.add_top_bar(Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False))
        self.set_child(view)
        self.set_can_close(False)

    def start(self) -> None:
        run_async(self._work, self._done)

    def _on_cancel(self, *_args) -> None:
        self.cancel_event.set()
        self.cancel_button.set_sensitive(False)
        self.cancel_button.set_label(_("Cancelling…"))

    def _work(self) -> Path:
        def on_progress(fraction: float) -> None:
            GLib.idle_add(lambda: (self.progress.set_fraction(fraction), False)[1])

        folder = Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or paths.real_home())
        verified = updates.download(self.release.deb, folder, updates.Client(),
                                    progress=on_progress, cancel=self.cancel_event)
        final = folder / self.release.deb.filename
        try:
            os.replace(verified, final)
        except OSError as exc:
            verified.unlink(missing_ok=True)
            raise updates.UpdateError(exc.strerror or str(exc)) from exc
        return final

    def _done(self, final, error) -> None:
        self.force_close()
        if error is not None:
            if not self.cancel_event.is_set():
                alert(self.window, _("Download failed"), _(str(error)))
            return
        self.window.toast(_("Downloaded. Confirm the installation in the window that opens."))
        open_with_default(self.window, final)
