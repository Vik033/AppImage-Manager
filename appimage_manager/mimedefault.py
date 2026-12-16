# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Make AppImage Manager the program that opens AppImages when they are double-clicked.

Needs the installed menu entry (from the .deb or ``install-user.sh``); when the app is run from a source
folder there is none and this is reported as unavailable.
"""

from __future__ import annotations

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

from . import APP_ID  # noqa: E402

MIME_TYPES = ("application/vnd.appimage", "application/x-iso9660-appimage")
DESKTOP_ID = APP_ID + ".desktop"


def _info() -> Gio.DesktopAppInfo | None:
    try:
        return Gio.DesktopAppInfo.new(DESKTOP_ID)
    except TypeError:  # PyGObject raises instead of returning None when there is no such menu entry
        return None


def available() -> bool:
    return _info() is not None


def is_default() -> bool:
    info = Gio.AppInfo.get_default_for_type(MIME_TYPES[0], False)
    return info is not None and info.get_id() == DESKTOP_ID


def set_default() -> None:
    """Raises ``GLib.Error`` or ``RuntimeError`` if that is not possible."""
    info = _info()
    if info is None:
        raise RuntimeError("not installed")
    for mime in MIME_TYPES:
        info.set_as_default_for_type(mime)


def reset() -> None:
    """Back to the system's choice - only if we are the default, so other choices stay untouched."""
    if is_default():
        for mime in MIME_TYPES:
            Gio.AppInfo.reset_type_associations(mime)
