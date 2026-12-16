# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Filesystem locations used by the installer.

Inside a snap, ``$HOME`` and ``$XDG_DATA_HOME`` point into the snap's private
directory. The menu entries must go to the *real* user directories, so we
prefer ``$SNAP_REAL_HOME`` when it is set.
"""

from __future__ import annotations

import os
from pathlib import Path


def real_home() -> Path:
    return Path(os.environ.get("SNAP_REAL_HOME") or Path.home())


def data_home() -> Path:
    if os.environ.get("SNAP_REAL_HOME"):
        return real_home() / ".local" / "share"
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg and os.path.isabs(xdg):
        return Path(xdg)
    return real_home() / ".local" / "share"


def config_home() -> Path:
    if os.environ.get("SNAP_REAL_HOME"):
        return real_home() / ".config"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg and os.path.isabs(xdg):
        return Path(xdg)
    return real_home() / ".config"


def applications_dir() -> Path:
    """Where the menu entries (.desktop files) live."""
    return data_home() / "applications"


def icons_dir() -> Path:
    """Private store for icons copied by the installer."""
    return data_home() / "appimage-installer" / "icons"


def default_install_dir() -> Path:
    return real_home() / "Applications"
