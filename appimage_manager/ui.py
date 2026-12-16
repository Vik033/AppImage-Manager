# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""GTK4 / libadwaita user interface."""

from __future__ import annotations

import os
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import (APP_ID, APP_NAME, WEBSITE, __version__, appimage, desktop, fuse, i18n, installer,  # noqa: E402
               mimedefault, paths, selfupdate, settings, updates)
from .edit_dialog import EditDialog  # noqa: E402
from .i18n import _  # noqa: E402
from .launch import launch_context  # noqa: E402
from .update_dialog import SelfUpdateDialog, UpdateDialog  # noqa: E402
from .ui_common import (CSS, IconChooser, alert, copy_to_clipboard, make_filter, pick_file, pick_folder,  # noqa: E402
                        pretty_path, run_async, set_icon)


# --------------------------------------------------------------------------
# Install page
# --------------------------------------------------------------------------

class InstallView(Gtk.Stack):
    """drop → loading → form → installing → done"""

    def __init__(self, window: "MainWindow"):
        super().__init__(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.window = window
        self.info: appimage.AppImageInfo | None = None
        self.install_dir = paths.default_install_dir()
        self._busy = False
        self.installed_app: installer.InstalledApp | None = None

        self.add_named(self._build_drop(), "drop")
        self.add_named(self._build_loading(), "loading")
        self.add_named(self._build_form(), "form")
        self.add_named(self._build_installing(), "installing")
        self.add_named(self._build_done(), "done")
        self.set_visible_child_name("drop")

    @property
    def busy(self) -> bool:
        return self._busy

    # ---- building the pages ------------------------------------------------

    def _build_drop(self) -> Gtk.Widget:
        button = Gtk.Button(label=_("Choose AppImage…"), halign=Gtk.Align.CENTER,
                            css_classes=["suggested-action", "pill"])
        button.connect("clicked", lambda *_: self.choose_file())
        self.drop_page = Adw.StatusPage(
            icon_name="folder-download-symbolic",
            title=_("Install an AppImage"),
            description=_("Drop an AppImage file here or choose one from your computer."),
            child=button)
        return self.drop_page

    def _build_loading(self) -> Gtk.Widget:
        spinner = Gtk.Spinner(spinning=True, halign=Gtk.Align.CENTER)
        spinner.set_size_request(48, 48)
        return Adw.StatusPage(title=_("Reading AppImage…"), child=spinner)

    def _build_installing(self) -> Gtk.Widget:
        self.progress = Gtk.ProgressBar(halign=Gtk.Align.CENTER)
        self.progress.set_size_request(240, -1)
        return Adw.StatusPage(title=_("Installing…"), child=self.progress)

    def _build_done(self) -> Gtk.Widget:
        self.done_page = Adw.StatusPage(icon_name="object-select-symbolic",
                                        description=_("You can find it in your application menu."))
        self.open_button = Gtk.Button(label=_("Open"), css_classes=["suggested-action", "pill"])
        self.open_button.connect("clicked", self._on_open_installed)
        again = Gtk.Button(label=_("Install another"), css_classes=["pill"])
        again.connect("clicked", lambda *_: self.reset())
        box = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        box.append(self.open_button)
        box.append(again)
        self.done_page.set_child(box)
        return self.done_page

    def _build_form(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24,
                      margin_top=24, margin_bottom=24, margin_start=12, margin_end=12)

        # header: big icon, name, file name
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.CENTER)
        self.preview = Gtk.Image(css_classes=["icon-frame"])
        set_icon(self.preview, None, 96)
        self.head_name = Gtk.Label(css_classes=["title-1"], wrap=True, justify=Gtk.Justification.CENTER)
        self.head_file = Gtk.Label(css_classes=["dim-label"], ellipsize=Pango.EllipsizeMode.END)
        self.head_note = Gtk.Label(css_classes=["dim-label", "caption"], wrap=True,
                                   justify=Gtk.Justification.CENTER, visible=False,
                                   label=_("Name and icon could not be read from this AppImage. "
                                           "Please check the name below."))
        self.read_details_button = Gtk.Button(label=_("Read details from the app…"), visible=False,
                                              css_classes=["pill"], halign=Gtk.Align.CENTER)
        self.read_details_button.connect("clicked", lambda *_args: self._confirm_read_details())
        self.fuse_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.CENTER, visible=False)
        self.fuse_label = Gtk.Label(css_classes=["caption"], wrap=True, justify=Gtk.Justification.CENTER)
        self.fuse_command = Gtk.Label(css_classes=["monospace", "caption"], selectable=True, wrap=True,
                                      justify=Gtk.Justification.CENTER)
        self.fuse_copy = Gtk.Button(label=_("Copy command"), css_classes=["flat"], halign=Gtk.Align.CENTER)
        self.fuse_copy.connect("clicked", lambda *_args: copy_to_clipboard(self.fuse_command.get_text()))
        for w in (self.fuse_label, self.fuse_command, self.fuse_copy):
            self.fuse_box.append(w)
        for w in (self.preview, self.head_name, self.head_file, self.head_note, self.read_details_button, self.fuse_box):
            head.append(w)
        box.append(head)

        # application group
        group = Adw.PreferencesGroup()
        self.name_row = Adw.EntryRow(title=_("Name"))
        self.name_row.connect("changed", self._on_name_changed)
        group.add(self.name_row)

        self.icons = IconChooser(self.window, self._update_preview)
        group.add(self.icons.row)

        self.sandbox_row = Adw.SwitchRow(
            title=_("Disable sandbox"), use_markup=False, visible=False,
            subtitle=_("Based on Electron. Ubuntu blocks its sandbox, so the app may not start without --no-sandbox. This lowers protection against untrusted content."))
        group.add(self.sandbox_row)
        box.append(group)

        # location group
        group2 = Adw.PreferencesGroup()
        self.loc_row = Adw.ActionRow(title=_("Install to"), use_markup=False, subtitle_selectable=False)
        change = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER,
                            css_classes=["flat"], tooltip_text=_("Choose folder"))
        change.connect("clicked", lambda *_: self._choose_folder())
        self.loc_row.add_suffix(change)
        self.loc_row.set_activatable_widget(change)
        group2.add(self.loc_row)
        self.move_row = Adw.SwitchRow(title=_("Move file"), active=True,
                                      subtitle=_("Remove the original from its current folder after installing"))
        group2.add(self.move_row)
        box.append(group2)

        # buttons
        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        cancel = Gtk.Button(label=_("Cancel"), css_classes=["pill"])
        cancel.connect("clicked", lambda *_: self.reset())
        self.install_button = Gtk.Button(css_classes=["suggested-action", "pill"])
        self.install_button.connect("clicked", lambda *_: self.start_install())
        buttons.append(cancel)
        buttons.append(self.install_button)
        box.append(buttons)
        self.run_once_button = Gtk.Button(
            child=Adw.ButtonContent(icon_name="media-playback-start-symbolic",
                                    label=_("Run once without installing")),
            css_classes=["pill"], halign=Gtk.Align.CENTER,
            tooltip_text=_("The file is made executable and started. Nothing is installed."))
        self.run_once_button.connect("clicked", lambda *_args: self._run_once())
        box.append(self.run_once_button)

        clamp = Adw.Clamp(maximum_size=520, tightening_threshold=400, child=box)
        return Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=clamp)

    # ---- choosing / loading a file -----------------------------------------

    def choose_file(self) -> None:
        downloads = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
        filters = [make_filter(_("AppImages"), ["*.AppImage", "*.appimage"]),
                   make_filter(_("All files"), ["*"])]
        pick_file(self.window, _("Select an AppImage"), filters, self.load,
                  Path(downloads) if downloads else None)

    def load(self, path: Path, in_place: bool = False) -> None:
        if self._busy:
            return
        known = None if in_place else self._installed_entry(path)
        if known is not None:  # e.g. double-click on an app that is already in the menu
            alert(self.window, _("“{name}” is already installed").format(name=known.name),
                  _("This file belongs to an app you installed. You can start it from here."),
                  [("start", _("Start"), Adw.ResponseAppearance.SUGGESTED)],
                  lambda response: response == "start" and self.window.launch(known))
            return
        self._busy = True
        self.window.show_install_tab()
        self.set_visible_child_name("loading")

        def done(info, error):
            self._busy = False
            if error is not None or info is None:
                self.set_visible_child_name("drop")
                alert(self.window, _("This does not look like an AppImage"),
                      _("“{name}” is not an AppImage and cannot be installed.").format(name=path.name))
                return
            self._show_form(info, in_place)

        run_async(lambda: appimage.inspect(path), done)

    def _show_form(self, info: appimage.AppImageInfo, in_place: bool = False) -> None:
        if self.info:
            self.info.cleanup()
        self.info = info

        self.name_row.set_text(info.name)
        self.head_file.set_label(info.path.name)
        self.head_note.set_visible(info.preview_limited)
        self.read_details_button.set_visible(info.preview_limited)
        self.icons.set_modes((["bundled"] if info.icon_path else []) + ["none", "custom"])
        # Electron apps cannot start their sandbox where Ubuntu restricts user namespaces
        self._update_fuse_note(info.path)
        self.sandbox_row.set_visible(info.is_electron)
        self.sandbox_row.set_active(info.is_electron and installer.sandbox_restricted())

        # "in place": the file already lies where it should, only add the menu entry
        self.install_dir = info.path.parent if in_place else paths.default_install_dir()
        self.loc_row.set_subtitle(pretty_path(self.install_dir))
        self.move_row.set_active(True)
        self.move_row.set_visible(not in_place)
        self.install_button.set_label(_("Add to menu") if in_place else _("Install"))
        self._update_preview()
        self.set_visible_child_name("form")
        self.name_row.grab_focus()

    @staticmethod
    def _installed_entry(path: Path) -> installer.InstalledApp | None:
        target = os.path.realpath(path)
        return next((a for a in installer.list_installed() if os.path.realpath(a.appimage_path) == target), None)

    def _update_fuse_note(self, path: Path) -> None:
        """Older AppImages cannot start without FUSE 2 - say so before the user installs."""
        missing = fuse.is_missing(path)
        self.fuse_box.set_visible(missing)
        if not missing:
            return
        command = fuse.install_command()
        self.fuse_label.set_label(_("This AppImage needs a component called FUSE 2 that is not installed on this computer, so it would not start.") + " " + (_("Install it with this command, then try again:") if command else _("Install the package that provides “libfuse.so.2” for your system, then try again.")))
        self.fuse_command.set_label(command or "")
        self.fuse_command.set_visible(bool(command))
        self.fuse_copy.set_visible(bool(command))

    def _run_once(self) -> None:
        if self.info is None:
            return
        sandbox = self.sandbox_row.get_visible() and self.sandbox_row.get_active()
        self.window.run_once(self.info.path, self.name_row.get_text().strip() or self.info.name, sandbox)

    # ---- reading details through the AppImage's own extractor ---------------------

    def _confirm_read_details(self) -> None:
        """Images we cannot parse (DwarFS) need the file's own extractor - that runs code."""
        if self._busy or not self.info:
            return
        path = self.info.path
        alert(self.window, _("Read details from the AppImage?"),
              _("To read the name and icon, the AppImage's built-in extractor is started. "
                "This runs code from the file, but not the app itself. Only continue if you trust the file."),
              [("read", _("Read details"), Adw.ResponseAppearance.SUGGESTED)],
              lambda response: response == "read" and self._read_details(path))

    def _read_details(self, path: Path) -> None:
        self._busy = True
        self.set_visible_child_name("loading")

        def done(info, error) -> None:
            self._busy = False
            self.set_visible_child_name("form")
            if error is not None or info is None or not info.metadata_found:
                if info is not None:
                    info.cleanup()
                self.window.toast(_("Could not read details from this AppImage."))
                return
            if self.info:
                self.info.cleanup()
            self.info = info
            self.name_row.set_text(info.name)
            self.head_note.set_visible(False)
            self.read_details_button.set_visible(False)
            self.icons.set_modes((["bundled"] if info.icon_path else []) + ["none", "custom"])
            self._update_preview()

        run_async(lambda: appimage.inspect_with_runtime(path), done)

    # ---- form interaction ----------------------------------------------------

    def _update_preview(self) -> None:
        mode = self.icons.mode
        icon = (self.info.icon_path if mode == "bundled" and self.info else
                self.icons.custom_icon if mode == "custom" else None)
        set_icon(self.preview, icon, 96)

    def _on_name_changed(self, row: Adw.EntryRow) -> None:
        text = row.get_text().strip()
        self.head_name.set_label(text)
        self.install_button.set_sensitive(bool(text))

    def _choose_folder(self) -> None:
        def chosen(path: Path) -> None:
            self.install_dir = path
            self.loc_row.set_subtitle(pretty_path(path))
        pick_folder(self.window, _("Choose folder"), self.install_dir, chosen)

    # ---- installing ------------------------------------------------------------

    def start_install(self, overwrite: bool = False) -> None:
        if self._busy or not self.info:
            return
        info, name = self.info, self.name_row.get_text().strip()
        request = installer.InstallRequest(
            info=info, name=name, install_dir=self.install_dir,
            icon_mode=self.icons.mode, custom_icon=self.icons.custom_icon,
            move=self.move_row.get_active(), overwrite=overwrite,
            options=installer.NO_SANDBOX if self.sandbox_row.get_visible() and self.sandbox_row.get_active() else "")

        self._busy = True
        self.progress.set_fraction(0)
        self.set_visible_child_name("installing")

        def on_progress(fraction: float) -> None:
            GLib.idle_add(lambda: (self.progress.set_fraction(fraction), False)[1])

        def done(app, error):
            self._busy = False
            if isinstance(error, installer.AlreadyExists):
                self.set_visible_child_name("form")
                alert(self.window, _("Already installed"),
                      _("“{name}” is already installed. Replace it with this file?").format(name=name),
                      [("replace", _("Replace"), Adw.ResponseAppearance.DESTRUCTIVE)],
                      lambda r: r == "replace" and self.start_install(overwrite=True))
            elif error is not None:
                self.set_visible_child_name("form")
                alert(self.window, _("Installation failed"), _(str(error)))
            else:
                self._show_done(app)

        run_async(lambda: installer.install(request, on_progress), done)

    def _show_done(self, app: installer.InstalledApp) -> None:
        self.installed_app = app
        self.done_page.set_title(_("{name} was installed").format(name=app.name))
        if self.info:
            self.info.cleanup()
            self.info = None
        self.set_visible_child_name("done")
        self.window.installed_view.refresh()
        if app.warnings:
            self.window.toast(" ".join(_(w) for w in app.warnings))

    def _on_open_installed(self, *_args) -> None:
        if self.installed_app:
            self.window.launch(self.installed_app)

    def reset(self) -> None:
        if self.info:
            self.info.cleanup()
            self.info = None
        self.set_visible_child_name("drop")


# --------------------------------------------------------------------------
# Installed page
# --------------------------------------------------------------------------

class InstalledView(Gtk.Stack):
    """Entries that launch an AppImage (ours + external) and loose AppImages."""

    def __init__(self, window: "MainWindow"):
        super().__init__(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.window = window
        self._rows: dict[Path, Gtk.Box] = {}  # desktop file -> slot for the warning button
        self._signature: tuple | None = None
        self.update_status: dict[Path, updates.UpdateStatus] = {}  # results of the last check

        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24,
                               margin_top=24, margin_bottom=24, margin_start=12, margin_end=12,
                               valign=Gtk.Align.START)
        clamp = Adw.Clamp(maximum_size=640, tightening_threshold=500, child=self.content)
        self.add_named(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=clamp), "list")

        go = Gtk.Button(label=_("Install an AppImage"), halign=Gtk.Align.CENTER,
                        css_classes=["suggested-action", "pill"])
        go.connect("clicked", lambda *_args: window.show_install_tab())
        self.add_named(Adw.StatusPage(
            icon_name="view-list-symbolic", title=_("Nothing installed yet"),
            description=_("AppImages you install here will show up in this list."), child=go), "empty")
        self.refresh()

    def refresh(self, only_if_changed: bool = False) -> None:
        """Rebuild the lists. With ``only_if_changed`` nothing happens if the data is the same
        (used when the window regains focus, so the list does not flicker or lose its scroll position)."""
        apps = installer.list_installed()
        loose = installer.find_unintegrated(apps)
        signature = (
            tuple((str(a.desktop_file), a.name, str(a.appimage_path), a.exists, a.icon_display,
                   tuple(a.exec.options) if a.exec else None, a.managed) for a in apps),
            tuple(str(p) for p in loose))
        if only_if_changed and signature == self._signature:
            return
        self._signature = signature
        while child := self.content.get_first_child():
            self.content.remove(child)
        self._rows.clear()
        if apps:
            group = Adw.PreferencesGroup()
            for app in apps:
                group.add(self._row(app))
            self.content.append(group)
        if loose:
            group = Adw.PreferencesGroup(
                title=_("Not in the menu"),
                description=_("AppImages in your folders that have no menu entry yet."))
            for path in loose:
                group.add(self._loose_row(path))
            self.content.append(group)
        self.set_visible_child_name("list" if apps or loose else "empty")
        if apps and installer.sandbox_restricted():  # looking into the images takes a moment
            run_async(lambda: {a.desktop_file: a for a in apps if installer.sandbox_problem(a)},
                      self._mark_sandbox_problems)

    def _mark_sandbox_problems(self, problems, error) -> None:
        for desktop_file, app in (problems or {}).items():
            slot = self._rows.get(desktop_file)
            if slot is None or slot.get_first_child():
                continue  # list was rebuilt meanwhile, or already marked
            tip = _("May not start: Ubuntu blocks the sandbox")
            button = Gtk.Button(icon_name="dialog-warning-symbolic", valign=Gtk.Align.CENTER,
                                css_classes=["flat", "warning"], tooltip_text=tip)
            button.update_property([Gtk.AccessibleProperty.LABEL], [f"{tip}: {app.name}"])
            button.connect("clicked", lambda *_args, a=app: self.window.offer_sandbox_fix(a))
            slot.append(button)

    def _row(self, app: installer.InstalledApp) -> Adw.ActionRow:
        parts = [] if app.managed else [_("External")]
        parts += [p for p in (app.version, GLib.format_size(app.size) if app.exists else "") if p]
        row = Adw.ActionRow(title=app.name, use_markup=False)
        if app.exists:
            row.set_subtitle(" · ".join(parts + [pretty_path(app.appimage_path.parent)]))
        else:
            row.set_subtitle(_("File missing"))
            row.add_css_class("error")
        row.set_subtitle_lines(1)

        icon = Gtk.Image()
        set_icon(icon, app.icon_display, 48)
        row.add_prefix(icon)

        status = self.update_status.get(app.desktop_file)
        if status is not None and status.available:
            tip = _("Update available")
            up = Gtk.Button(icon_name="software-update-available-symbolic", valign=Gtk.Align.CENTER,
                            css_classes=["flat", "accent"], tooltip_text=tip)
            up.update_property([Gtk.AccessibleProperty.LABEL], [f"{tip}: {app.name}"])
            up.connect("clicked", lambda *_args, a=app, s=status: self.window.offer_update(a, s))
            row.add_suffix(up)

        slot = Gtk.Box()  # filled with a warning button if the app will not start
        row.add_suffix(slot)
        self._rows[app.desktop_file] = slot

        def button(icon_name: str, tooltip: str, callback) -> Gtk.Button:
            b = Gtk.Button(icon_name=icon_name, valign=Gtk.Align.CENTER, css_classes=["flat"],
                           tooltip_text=tooltip)
            b.update_property([Gtk.AccessibleProperty.LABEL], [f"{tooltip}: {app.name}"])
            b.connect("clicked", lambda *_args: callback(app))
            row.add_suffix(b)
            return b

        if app.exists:
            button("media-playback-start-symbolic", _("Open"), self.window.launch)
        if app.exec is not None:
            button("document-edit-symbolic", _("Edit"), lambda a: EditDialog(self.window, a).present(self.window))
        row.add_suffix(self._row_menu(app))
        return row

    def _row_menu(self, app: installer.InstalledApp) -> Gtk.MenuButton:
        actions = Gio.SimpleActionGroup()
        for name, callback, enabled in (("show", self._show_in_files, app.exists),
                                        ("uninstall", self._confirm_uninstall, True)):
            action = Gio.SimpleAction.new(name, None)
            action.set_enabled(enabled)
            action.connect("activate", lambda *_args, cb=callback: cb(app))
            actions.add_action(action)
        menu = Gio.Menu()
        menu.append(_("Show in Files"), "row.show")
        menu.append(_("Uninstall"), "row.uninstall")
        more = Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu, valign=Gtk.Align.CENTER,
                              css_classes=["flat"], tooltip_text=_("More actions"))
        more.update_property([Gtk.AccessibleProperty.LABEL], [f"{_('More actions')}: {app.name}"])
        more.insert_action_group("row", actions)
        return more

    def _show_in_files(self, app: installer.InstalledApp) -> None:
        launcher = Gtk.FileLauncher.new(Gio.File.new_for_path(str(app.appimage_path)))

        def done(source, result) -> None:
            try:
                source.open_containing_folder_finish(result)
            except GLib.Error as exc:
                if not exc.matches(Gtk.dialog_error_quark(), int(Gtk.DialogError.DISMISSED)):
                    alert(self.window, _("Could not open the folder"), exc.message)

        launcher.open_containing_folder(self.window, None, done)

    def _loose_row(self, path: Path) -> Adw.ActionRow:
        row = Adw.ActionRow(title=appimage.guess_name(path), use_markup=False)
        try:
            size = GLib.format_size(path.stat().st_size)
        except OSError:
            size = ""
        row.set_subtitle(" · ".join(p for p in (size, pretty_path(path.parent)) if p))
        row.set_subtitle_lines(1)
        icon = Gtk.Image()
        set_icon(icon, None, 48)
        row.add_prefix(icon)
        add = Gtk.Button(label=_("Add to menu"), valign=Gtk.Align.CENTER, css_classes=["flat"])
        add.connect("clicked", lambda *_args: self.window.open_file(path, in_place=True))
        row.add_suffix(add)
        return row

    def _confirm_uninstall(self, app: installer.InstalledApp) -> None:
        def respond(response: str) -> None:
            if response != "uninstall":
                return
            try:
                installer.uninstall(app)
            except installer.InstallError as exc:
                alert(self.window, _("Uninstalling failed"), _(str(exc)))
                return
            self.refresh()
            self.window.toast(_("{name} was uninstalled").format(name=app.name))

        body = (_("The AppImage file, its menu entry and its icon will be removed.") if app.icon_path
                else _("The AppImage file and its menu entry will be removed."))
        alert(self.window, _("Uninstall “{name}”?").format(name=app.name), body,
              [("uninstall", _("Uninstall"), Adw.ResponseAppearance.DESTRUCTIVE)], respond)


# --------------------------------------------------------------------------
# Window & application
# --------------------------------------------------------------------------

EARLY_EXIT_SECONDS = 15  # an app that dies this soon after starting failed to start


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title=APP_NAME, default_width=640, default_height=720)
        self.set_size_request(360, 480)
        self._checking = False

        self.stack = Adw.ViewStack()
        self.installed_view = InstalledView(self)
        self.install_view = InstallView(self)
        self.stack.add_titled_with_icon(self.install_view, "install", _("Install"), "folder-download-symbolic")
        self.stack.add_titled_with_icon(self.installed_view, "installed", _("Installed"), "view-list-symbolic")
        self.stack.connect("notify::visible-child-name", self._on_tab_changed)

        header_switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        header = Adw.HeaderBar(title_widget=header_switcher)
        languages = Gio.Menu()
        languages.append("English", "app.language('en')")
        languages.append("Deutsch", "app.language('de')")
        main_menu = Gio.Menu()
        section_open, section_lang, section_app = Gio.Menu(), Gio.Menu(), Gio.Menu()
        section_open.append(_("Choose AppImage…"), "app.open")
        section_open.append(_("Check for updates"), "app.check-updates")
        section_lang.append_submenu(_("Language"), languages)
        themes = Gio.Menu()
        themes.append(_("System default"), "app.theme('system')")
        themes.append(_("Light"), "app.theme('light')")
        themes.append(_("Dark"), "app.theme('dark')")
        section_lang.append_submenu(_("Appearance"), themes)
        section_lang.append(_("Open AppImages with this app"), "app.default-handler")
        section_app.append(_("About AppImage Manager"), "app.about")
        section_app.append(_("Quit"), "app.quit")
        for section in (section_open, section_lang, section_app):
            main_menu.append_section(None, section)
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=main_menu,
                                       primary=True, tooltip_text=_("Main menu")))
        bottom_switcher = Adw.ViewSwitcherBar(stack=self.stack)

        # "a newer AppImage Manager exists" - shown after "Check for updates", never by itself
        self.banner = Adw.Banner(revealed=False)
        self.banner.connect("button-clicked", self._on_banner_clicked)
        self._release: selfupdate.Release | None = None

        view = Adw.ToolbarView(content=self.stack)
        view.add_top_bar(header)
        view.add_top_bar(self.banner)
        view.add_bottom_bar(bottom_switcher)
        self.toasts = Adw.ToastOverlay(child=view)
        self.set_content(self.toasts)
        self.connect("notify::is-active", self._on_active_changed)
        self.connect("close-request", self._on_close_request)

        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 520sp"))
        narrow.add_setter(bottom_switcher, "reveal", True)
        narrow.add_setter(header_switcher, "visible", False)
        self.add_breakpoint(narrow)

        # drag & drop anywhere in the window
        target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        target.connect("drop", self._on_drop)
        target.connect("enter", lambda *_: self._set_hover(True) or Gdk.DragAction.COPY)
        target.connect("leave", lambda *_: self._set_hover(False))
        self.toasts.add_controller(target)

    # -- API used by the pages ---------------------------------------------------

    def toast(self, message: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=message))

    def show_installed_tab(self) -> None:
        self.stack.set_visible_child_name("installed")

    def show_install_tab(self) -> None:
        self.stack.set_visible_child_name("install")

    def open_file(self, path: Path, in_place: bool = False) -> None:
        self.install_view.load(path, in_place)

    def launch(self, app: installer.InstalledApp) -> None:
        """Start an installed app and explain it if it dies right away (e.g. blocked sandbox)."""
        self._start(Gio.DesktopAppInfo.new_from_filename(str(app.desktop_file)), app.name, app, app.appimage_path)

    def run_once(self, path: Path, name: str, sandbox: bool) -> None:
        """Start an AppImage without installing it (it is made executable if needed)."""
        try:
            mode = path.stat().st_mode
            if not os.access(path, os.X_OK):
                path.chmod(mode | 0o755)
            parts = desktop.ExecParts(program=str(path), options=[installer.NO_SANDBOX] if sandbox else [])
            info = Gio.AppInfo.create_from_commandline(parts.to_exec(), name, Gio.AppInfoCreateFlags.NONE)
        except (OSError, GLib.Error) as exc:
            alert(self, _("Could not start the application"), getattr(exc, "strerror", None) or str(exc))
            return
        self.toast(_("Started {name}").format(name=name))
        self._start(info, name, None, path)

    def _start(self, info, name: str, app: installer.InstalledApp | None, path: Path | None) -> None:
        started = GLib.get_monotonic_time()

        def on_pid(_info, pid, *_data) -> None:
            GLib.child_watch_add(GLib.PRIORITY_DEFAULT, pid,
                                 lambda _pid, status, *_d: self._on_app_exited(app, name, path, status, started))

        try:
            if info is None:
                raise GLib.Error("invalid desktop entry")
            info.launch_uris_as_manager([], launch_context(), GLib.SpawnFlags.DO_NOT_REAP_CHILD,
                                       None, None, on_pid, None)
        except GLib.Error as exc:
            alert(self, _("Could not start the application"), exc.message)

    def _on_app_exited(self, app: installer.InstalledApp | None, name: str, path: Path | None,
                       status: int, started: int) -> None:
        if (GLib.get_monotonic_time() - started) / 1_000_000 > EARLY_EXIT_SECONDS:
            return  # it ran for a while - whatever happened later is not a start problem
        try:
            GLib.spawn_check_wait_status(status)
            return  # exited cleanly (e.g. handed over to a running instance)
        except GLib.Error:
            pass

        def current():  # the entry may have been edited meanwhile; only installed apps can get the sandbox fix
            fresh = (next((a for a in installer.list_installed() if a.desktop_file == app.desktop_file), app)
                     if app is not None else None)
            return fresh, bool(fresh and installer.sandbox_problem(fresh)), bool(path and fuse.is_missing(path))

        def decide(result, error) -> None:
            fresh, blocked, no_fuse = result if error is None else (app, False, False)
            if blocked:
                self.offer_sandbox_fix(fresh, relaunch=True)
            elif no_fuse:
                self.offer_fuse_help(name)
            else:
                alert(self, _("“{name}” closed right after starting").format(name=name),
                      _("It may need different launch options or something is missing. "
                        "Start it from a terminal to see the error message."))

        run_async(current, decide)

    def offer_fuse_help(self, name: str) -> None:
        """Older AppImages need FUSE 2; explain it and offer the command for this system."""
        command = fuse.install_command()
        body = (_("“{name}” needs a component called FUSE 2 that is not installed on this computer. Open a terminal and run this command, then start it again:\n\n{command}") if command else _("“{name}” needs a component called FUSE 2 that is not installed on this computer. Install the package that provides “libfuse.so.2” for your system, then start it again.")).format(name=name, command=command)
        alert(self, _("This app needs FUSE 2"), body,
              [("copy", _("Copy command"), Adw.ResponseAppearance.SUGGESTED)] if command else None,
              (lambda response: response == "copy" and copy_to_clipboard(command)) if command else None)

    def offer_sandbox_fix(self, app: installer.InstalledApp, relaunch: bool = False) -> None:
        """Explain the blocked Electron sandbox and offer to add ``--no-sandbox``."""
        def respond(response: str) -> None:
            if response != "fix":
                return

            def done(updated, error) -> None:
                if error is not None:
                    alert(self, _("Saving failed"), _(str(error)))
                    return
                self.installed_view.refresh()
                self.toast(_("{name} was saved").format(name=updated.name))
                if relaunch:
                    self.launch(updated)

            run_async(lambda: installer.enable_no_sandbox(app), done)

        label = _("Disable sandbox and start") if relaunch else _("Disable sandbox")
        alert(self, _("Ubuntu blocks the start of this app"), _("“{name}” is based on Electron. Ubuntu prevents such apps from starting their sandbox, so they close immediately. Disabling the sandbox (--no-sandbox) fixes this but lowers protection against untrusted content.").format(name=app.name),
              [("fix", label, Adw.ResponseAppearance.SUGGESTED)], respond)

    # -- internals -----------------------------------------------------------------

    # -- update check (only on request) ------------------------------------------------

    def check_updates(self) -> None:
        if self._checking:
            return

        def start() -> None:
            self._checking = True
            self.show_installed_tab()
            self.toast(_("Checking for updates…"))
            apps = [a for a in installer.list_installed() if a.exists]

            def work() -> tuple[dict, selfupdate.Release | None]:
                client, results = updates.Client(), {}
                for app in apps:
                    if updates.find_source(app.appimage_path) is None:
                        continue  # nothing to ask for this one
                    try:
                        results[app.desktop_file] = updates.check(app.appimage_path, client)
                    except updates.UpdateError as exc:
                        results[app.desktop_file] = exc
                try:  # and is there a newer AppImage Manager itself?
                    release = selfupdate.check(client)
                except updates.UpdateError:
                    release = None
                return results, release

            run_async(work, self._on_updates_checked)

        if settings.load().get("update_info_shown"):
            start()
            return

        def respond(response: str) -> None:
            if response == "check":
                settings.save(update_info_shown=True)
                start()

        alert(self, _("Check for updates?"), _("AppImage Manager will contact the update servers named inside your AppImages (for example github.com), and GitHub to see whether a newer AppImage Manager exists, and compare file fingerprints. Nothing else is sent. Updates are only downloaded when you choose to."),
              [("check", _("Check now"), Adw.ResponseAppearance.SUGGESTED)], respond)

    def _show_release_banner(self, release: selfupdate.Release | None) -> None:
        self._release = release
        if release is None:
            self.banner.set_revealed(False)
            return
        direct = selfupdate.install_kind() == "deb" and release.deb is not None
        self.banner.set_title(_("AppImage Manager {version} is available").format(version=release.version))
        self.banner.set_button_label(_("Download") if direct else _("Open download page"))
        self.banner.set_revealed(True)

    def _on_banner_clicked(self, *_args) -> None:
        release = self._release
        if release is None:
            return
        if selfupdate.install_kind() == "deb" and release.deb is not None:
            dialog = SelfUpdateDialog(self, release)
            dialog.present(self)
            dialog.start()
        else:
            Gtk.UriLauncher.new(release.page).launch(self, None, lambda *_a: None)

    def _on_updates_checked(self, result, error) -> None:
        self._checking = False
        if error is not None:
            alert(self, _("Check for updates"), _(str(error)))
            return
        results, release = result
        self._show_release_banner(release)
        statuses = {f: r for f, r in results.items() if isinstance(r, updates.UpdateStatus)}
        failed = sum(1 for r in results.values() if isinstance(r, updates.UpdateError))
        self.installed_view.update_status = statuses
        self.installed_view.refresh()
        available = sum(1 for s in statuses.values() if s.available)
        if not results and release is not None:
            message = _("AppImage Manager {version} is available").format(version=release.version)
        elif not results:
            message = _("None of your AppImages carries update information.")
        elif available == 1:
            message = _("1 update available")
        elif available:
            message = _("{n} updates available").format(n=available)
        elif statuses:
            message = _("Everything is up to date")
        else:
            message = _("Could not check for updates")
        if failed and statuses:
            message += " " + _("{n} could not be checked.").format(n=failed)
        self.toast(message)

    def offer_update(self, app: installer.InstalledApp, status: updates.UpdateStatus) -> None:
        body = _("A newer version is available from {host} ({size}). It is checked against the fingerprint (SHA-1) the server publishes. AppImages are usually not signed, so only update from sources you trust.").format(host=status.remote.host, size=GLib.format_size(status.remote.length))

        def respond(response: str) -> None:
            if response == "update":
                dialog = UpdateDialog(self, app, status)
                dialog.present(self)
                dialog.start()

        alert(self, _("Update “{name}”?").format(name=app.name), body,
              [("update", _("Update"), Adw.ResponseAppearance.SUGGESTED)], respond)

    def _on_active_changed(self, *_args) -> None:
        """Things change outside the app too (files deleted, entries added): catch up on focus."""
        if self.is_active() and self.stack.get_visible_child_name() == "installed":
            self.installed_view.refresh(only_if_changed=True)

    def _on_close_request(self, *_args) -> bool:
        if self.install_view.busy:  # closing now would leave a half-copied file behind
            self.toast(_("Please wait until the installation is finished."))
            return True
        return False

    def _on_tab_changed(self, *_args) -> None:
        if self.stack.get_visible_child_name() == "installed":
            self.installed_view.refresh()

    def _set_hover(self, on: bool) -> None:
        page = self.install_view.drop_page
        (page.add_css_class if on else page.remove_css_class)("drop-hover")

    def _on_drop(self, _target, value, _x, _y) -> bool:
        self._set_hover(False)
        files = value.get_files() if isinstance(value, Gdk.FileList) else []
        for f in files:
            if f.get_path():
                self.open_file(Path(f.get_path()))
                return True
        return False


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        GLib.set_application_name(APP_NAME)

    def do_startup(self):
        Adw.Application.do_startup(self)
        i18n.set_language(settings.get_language())  # before any widget with text is built
        action = Gio.SimpleAction.new_stateful(
            "language", GLib.VariantType.new("s"), GLib.Variant.new_string(i18n.get_language()))
        action.connect("activate", self._on_language)
        self.add_action(action)
        theme = Gio.SimpleAction.new_stateful(
            "theme", GLib.VariantType.new("s"), GLib.Variant.new_string(settings.get_theme()))
        theme.connect("activate", self._on_theme)
        self.add_action(theme)
        handler = Gio.SimpleAction.new_stateful("default-handler", None,
                                                GLib.Variant.new_boolean(mimedefault.is_default()))
        handler.set_enabled(mimedefault.available())  # needs the installed menu entry (.deb / install script)
        handler.connect("activate", self._on_default_handler)
        self.add_action(handler)
        self._apply_theme(settings.get_theme())
        for name, callback in (("open", self._on_open), ("about", self._on_about), ("quit", self._on_quit),
                               ("check-updates", self._on_check_updates)):
            simple = Gio.SimpleAction.new(name, None)
            simple.connect("activate", callback)
            self.add_action(simple)
        self.set_accels_for_action("app.open", ["<Control>o"])
        self.set_accels_for_action("app.quit", ["<Control>q"])
        self.set_accels_for_action("app.check-updates", ["<Control>u"])
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        # when running from a source checkout the app icon is not installed system-wide
        bundled = Path(__file__).resolve().parent.parent / "data" / "icons"
        if bundled.is_dir():
            Gtk.IconTheme.get_for_display(display).add_search_path(str(bundled))
        Gtk.Window.set_default_icon_name(APP_ID)

    def _on_open(self, *_args) -> None:
        win = self.props.active_window
        if win is not None and not win.install_view.busy:
            win.show_install_tab()
            win.install_view.choose_file()

    def _on_check_updates(self, *_args) -> None:
        win = self.props.active_window
        if win is not None:
            win.check_updates()

    def _on_about(self, *_args) -> None:
        about = Adw.AboutDialog(
            application_name=APP_NAME, application_icon=APP_ID, version=__version__,
            comments=_("Install and manage AppImages"), developer_name="Vik033",
            copyright="© 2026 Vik033", license_type=Gtk.License.GPL_3_0,
            website=WEBSITE, issue_url=WEBSITE + "/issues")
        about.present(self.props.active_window)

    def _on_quit(self, *_args) -> None:
        win = self.props.active_window
        if win is not None and win.install_view.busy:
            win.toast(_("Please wait until the installation is finished."))
            return
        self.quit()

    def _on_default_handler(self, action: Gio.SimpleAction, _param) -> None:
        win = self.props.active_window
        try:
            if action.get_state().get_boolean():
                mimedefault.reset()
            else:
                mimedefault.set_default()
        except (GLib.Error, RuntimeError):
            if win is not None:
                win.toast(_("Could not change the setting."))
            return
        now = mimedefault.is_default()
        action.set_state(GLib.Variant.new_boolean(now))
        if win is not None:
            win.toast(_("AppImages now open in AppImage Manager.") if now else _("AppImages open as before."))

    @staticmethod
    def _apply_theme(theme: str) -> None:
        scheme = {"light": Adw.ColorScheme.FORCE_LIGHT, "dark": Adw.ColorScheme.FORCE_DARK}.get(
            theme, Adw.ColorScheme.DEFAULT)  # DEFAULT = follow the system setting
        Adw.StyleManager.get_default().set_color_scheme(scheme)

    def _on_theme(self, action: Gio.SimpleAction, param: GLib.Variant) -> None:
        theme = param.get_string()
        settings.save(theme=theme)
        action.set_state(param)
        self._apply_theme(theme)

    def _on_language(self, action: Gio.SimpleAction, param: GLib.Variant) -> None:
        lang = param.get_string()
        if lang == i18n.get_language():
            return
        old = self.props.active_window
        if old is not None and old.install_view.busy:  # a rebuild would lose the running install
            old.toast(_("Please wait until the installation is finished."))
            return
        settings.save(language=lang)
        i18n.set_language(lang)
        action.set_state(param)
        if old is not None:
            self._rebuild(old)

    def _rebuild(self, old: MainWindow) -> None:
        """Texts are set when widgets are built, so a language change builds a fresh window."""
        new = MainWindow(self)
        new.set_default_size(old.get_width(), old.get_height())
        if old.is_maximized():
            new.maximize()
        new.stack.set_visible_child_name(old.stack.get_visible_child_name())
        new.present()
        old.destroy()

    def _window(self) -> MainWindow:
        return self.props.active_window or MainWindow(self)

    def do_activate(self):
        self._window().present()

    def do_open(self, files, _n_files, _hint):
        win = self._window()
        win.present()
        for f in files:
            if f.get_path():
                win.open_file(Path(f.get_path()))
                break
