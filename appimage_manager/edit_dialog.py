# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Dialog to change name, icon, launch options and location of an entry."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from . import appimage, desktop, installer  # noqa: E402
from .i18n import _  # noqa: E402
from .ui_common import IconChooser, alert, pick_folder, pretty_path, run_async, set_icon  # noqa: E402


class EditDialog(Adw.Dialog):
    def __init__(self, window, app: installer.InstalledApp):
        super().__init__(title=_("Edit"), content_width=480)
        self.window, self.app = window, app
        self.info: appimage.AppImageInfo | None = None  # for the "from the AppImage" icon
        self.new_dir: Path | None = None
        self._busy = False
        self._closed = False
        self._syncing = False

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                      margin_top=12, margin_bottom=24, margin_start=12, margin_end=12)

        self.preview = Gtk.Image(css_classes=["icon-frame"], halign=Gtk.Align.CENTER)
        box.append(self.preview)

        if not app.managed:
            note = Gtk.Label(label=_("This entry was not created by AppImage Manager. "
                                     "Saving adopts it; everything else in it stays unchanged."),
                             css_classes=["dim-label", "caption"], wrap=True,
                             justify=Gtk.Justification.CENTER)
            box.append(note)

        group = Adw.PreferencesGroup()
        self.name_row = Adw.EntryRow(title=_("Name"), text=app.name)
        self.name_row.connect("changed", self._on_name_changed)
        group.add(self.name_row)

        self.icons = IconChooser(window, self._update_preview)
        self.icons.set_modes(["keep", "none", "custom"])
        group.add(self.icons.row)

        self.options_row = Adw.EntryRow(title=_("Launch options"),
                                        text=app.exec.options_text() if app.exec else "")
        group.add(self.options_row)

        self.sandbox_row = Adw.SwitchRow(
            title=_("Disable sandbox"), use_markup=False,
            subtitle=_("Based on Electron. Ubuntu blocks its sandbox, so the app may not start without --no-sandbox. This lowers protection against untrusted content."))
        self.sandbox_row.set_visible(self._has_no_sandbox())
        self.sandbox_row.set_active(self._has_no_sandbox())
        self.sandbox_row.connect("notify::active", self._on_sandbox_switched)
        self.options_row.connect("changed", self._on_options_changed)
        group.add(self.sandbox_row)
        box.append(group)

        group2 = Adw.PreferencesGroup()
        self.loc_row = Adw.ActionRow(title=_("Location"), use_markup=False,
                                     subtitle=pretty_path(app.appimage_path.parent))
        self.loc_button = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER,
                                     css_classes=["flat"], tooltip_text=_("Choose folder"),
                                     sensitive=app.exists)
        self.loc_button.connect("clicked", lambda *_args: self._choose_folder())
        self.loc_row.add_suffix(self.loc_button)
        self.loc_row.set_activatable_widget(self.loc_button)
        group2.add(self.loc_row)
        if not app.exists:
            group2.set_description(_("The AppImage file is missing, so it cannot be moved."))
        box.append(group2)

        self.progress = Gtk.ProgressBar(visible=False)
        box.append(self.progress)

        clamp = Adw.Clamp(maximum_size=520, child=box)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                    child=clamp)

        cancel = Gtk.Button(label=_("Cancel"))
        cancel.connect("clicked", lambda *_args: self.close())
        self.save_button = Gtk.Button(label=_("Save"), css_classes=["suggested-action"])
        self.save_button.connect("clicked", lambda *_args: self._save())
        self.spinner = Gtk.Spinner(visible=False)
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        header.pack_start(cancel)
        header.pack_end(self.save_button)
        header.pack_end(self.spinner)

        view = Adw.ToolbarView(content=scroll)
        view.add_top_bar(header)
        self.set_child(view)
        self.set_default_widget(self.save_button)
        self.connect("closed", self._on_closed)

        self._update_preview()
        if app.exists:  # offer the icon packed into the AppImage, if there is one
            run_async(lambda: appimage.inspect(app.appimage_path), self._on_inspected)

    # ---- state -----------------------------------------------------------------

    def _on_closed(self, *_args) -> None:
        self._closed = True
        if self.info:
            self.info.cleanup()

    def _on_inspected(self, info, error) -> None:
        if error is not None or info is None:
            return
        if self._closed:
            info.cleanup()
            return
        if info.is_electron:  # offer the sandbox switch even if it is currently off
            self.sandbox_row.set_visible(True)
        if not info.icon_path or self.icons.custom_icon or self.icons.row.get_selected() != 0:
            info.cleanup()  # no icon to offer, or the user already moved on
            return
        self.info = info
        self.icons.set_modes(["keep", "bundled", "none", "custom"])

    # ---- --no-sandbox switch <-> launch options text ------------------------------

    def _has_no_sandbox(self) -> bool:
        return installer.NO_SANDBOX in desktop.parse_options(self.options_row.get_text())

    def _on_sandbox_switched(self, row, _param) -> None:
        if self._syncing:
            return
        tokens = [t for t in desktop.parse_options(self.options_row.get_text()) if t != installer.NO_SANDBOX]
        if row.get_active():
            tokens.append(installer.NO_SANDBOX)
        self._syncing = True
        self.options_row.set_text(desktop.join_options(tokens))
        self._syncing = False

    def _on_options_changed(self, _row) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.sandbox_row.set_active(self._has_no_sandbox())
        self._syncing = False

    def _update_preview(self) -> None:
        mode = self.icons.mode
        icon = (self.app.icon_display if mode == "keep" else
                self.info.icon_path if mode == "bundled" and self.info else
                self.icons.custom_icon if mode == "custom" else None)
        set_icon(self.preview, icon, 72)

    def _on_name_changed(self, row: Adw.EntryRow) -> None:
        self.save_button.set_sensitive(bool(row.get_text().strip()) and not self._busy)

    def _choose_folder(self) -> None:
        def chosen(path: Path) -> None:
            self.new_dir = path
            self.loc_row.set_subtitle(pretty_path(path))
        pick_folder(self.window, _("Choose folder"), self.new_dir or self.app.appimage_path.parent, chosen)

    # ---- saving ----------------------------------------------------------------------

    def _save(self) -> None:
        if self._busy:
            return
        request = installer.UpdateRequest(
            app=self.app, name=self.name_row.get_text(), icon_mode=self.icons.mode,
            custom_icon=self.icons.custom_icon,
            bundled_icon=self.info.icon_path if self.info else None,
            options=self.options_row.get_text(), new_dir=self.new_dir)
        moving = bool(self.new_dir and self.new_dir != self.app.appimage_path.parent)

        self._set_busy(True, moving)

        def on_progress(fraction: float) -> None:
            GLib.idle_add(lambda: (self.progress.set_fraction(fraction), False)[1])

        def done(updated, error):
            self._set_busy(False, False)
            if error is not None:
                alert(self, _("Saving failed"), _(str(error)))
                return
            self.force_close()
            self.window.installed_view.refresh()
            self.window.toast(_("{name} was saved").format(name=updated.name))
            if updated.warnings:
                self.window.toast(" ".join(_(w) for w in updated.warnings))

        run_async(lambda: installer.update(request, on_progress), done)

    def _set_busy(self, busy: bool, show_progress: bool) -> None:
        self._busy = busy
        self.set_can_close(not busy)
        self.save_button.set_sensitive(not busy and bool(self.name_row.get_text().strip()))
        self.spinner.set_visible(busy)
        self.spinner.set_spinning(busy)
        self.progress.set_visible(busy and show_progress)
        self.progress.set_fraction(0)
        for w in (self.name_row, self.icons.row, self.options_row, self.loc_row):
            w.set_sensitive(not busy)
