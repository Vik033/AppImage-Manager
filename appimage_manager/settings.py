# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Small persistent user settings (``~/.config/appimage-installer/settings.json``)."""

from __future__ import annotations

import json
import os

from . import paths

LANGUAGES = ("en", "de")
DEFAULT_LANGUAGE = "en"
THEMES = ("system", "light", "dark")
DEFAULT_THEME = "system"


def _file():
    return paths.config_home() / "appimage-installer" / "settings.json"


def load() -> dict:
    """Return the stored settings; anything unreadable counts as "no settings"."""
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(**changes) -> None:
    """Merge ``changes`` into the stored settings. Failing to save is not fatal."""
    data = load()
    data.update(changes)
    path = _file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def get_language() -> str:
    lang = load().get("language")
    return lang if lang in LANGUAGES else DEFAULT_LANGUAGE


def get_theme() -> str:
    """``system`` (follow the desktop), ``light`` or ``dark``."""
    theme = load().get("theme")
    return theme if theme in THEMES else DEFAULT_THEME
