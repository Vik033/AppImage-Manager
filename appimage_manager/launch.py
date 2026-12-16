# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""How we start other applications."""

from __future__ import annotations

import os

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

# Inside a snap these point at *the snap's* libraries. An AppImage brings its own, so
# inheriting them can make it crash or pick up the wrong versions.
SNAP_ENV_TO_DROP = (
    "LD_LIBRARY_PATH", "LD_PRELOAD", "PYTHONPATH", "PYTHONHOME", "GI_TYPELIB_PATH",
    "GTK_PATH", "GTK_EXE_PREFIX", "GTK_IM_MODULE_FILE", "GDK_PIXBUF_MODULE_FILE",
    "GDK_PIXBUF_MODULEDIR", "GIO_MODULE_DIR", "GSETTINGS_SCHEMA_DIR",
    "LIBGL_DRIVERS_PATH", "__EGL_VENDOR_LIBRARY_DIRS", "PERL5LIB",
)


def launch_context() -> Gio.AppLaunchContext:
    """A launch context whose children do not inherit the snap's library paths."""
    context = Gio.AppLaunchContext()
    if os.environ.get("SNAP"):
        for name in SNAP_ENV_TO_DROP:
            context.unsetenv(name)
    return context
