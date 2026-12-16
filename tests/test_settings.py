# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
import json

import pytest

from appimage_manager import i18n, paths, settings


@pytest.fixture(autouse=True)
def english_after():
    yield
    i18n.set_language("en")  # the language is global state


def test_default_language_is_english_regardless_of_system_locale(monkeypatch):
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    monkeypatch.setenv("LANGUAGE", "de")
    assert settings.get_language() == "en"


def test_language_roundtrip_and_file_location(isolated_home):
    settings.save(language="de")
    assert settings.get_language() == "de"
    assert (isolated_home / ".config/appimage-installer/settings.json").is_file()
    settings.save(language="en")
    assert settings.get_language() == "en"


def test_save_keeps_other_keys():
    settings.save(language="de", other=1)
    settings.save(language="en")
    assert settings.load() == {"language": "en", "other": 1}


@pytest.mark.parametrize("content", ["not json", "[1, 2]", '{"language": "fr"}', '{"language": 5}', ""])
def test_garbage_settings_fall_back_to_english(isolated_home, content):
    f = isolated_home / ".config/appimage-installer/settings.json"
    f.parent.mkdir(parents=True)
    f.write_text(content)
    assert settings.get_language() == "en"


def test_save_failure_is_not_fatal(isolated_home):
    (isolated_home / ".config").write_text("a file where the folder should be")
    settings.save(language="de")  # must not raise
    assert settings.get_language() == "en"


def test_config_home_honours_xdg_and_snap(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    assert paths.config_home() == tmp_path / "cfg"
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative/path")  # ignored: must be absolute
    assert paths.config_home() == paths.real_home() / ".config"
    monkeypatch.setenv("SNAP_REAL_HOME", str(tmp_path / "real"))
    assert paths.config_home() == tmp_path / "real/.config"


def test_translation_switches_at_runtime():
    assert i18n._("Install") == "Install"
    i18n.set_language("de")
    assert i18n._("Install") == "Installieren"
    assert i18n._("never translated string") == "never translated string"  # falls back to the key
    i18n.set_language("xx")  # unknown languages mean English
    assert i18n.get_language() == "en"


def test_theme_defaults_to_system_and_roundtrips():
    assert settings.get_theme() == "system"
    for theme in ("dark", "light", "system"):
        settings.save(theme=theme)
        assert settings.get_theme() == theme


@pytest.mark.parametrize("value", ["blue", 3, None, ""])
def test_unknown_theme_falls_back_to_system(value):
    settings.save(theme=value)
    assert settings.get_theme() == "system"


def test_language_and_theme_do_not_overwrite_each_other():
    settings.save(language="de")
    settings.save(theme="dark")
    assert (settings.get_language(), settings.get_theme()) == ("de", "dark")


def test_tests_never_write_outside_their_own_home(isolated_home, monkeypatch):
    """Guard for the test setup itself: no matter what the outer environment sets."""
    from appimage_manager import paths
    for folder in (paths.config_home(), paths.data_home(), paths.applications_dir(),
                   paths.icons_dir(), paths.default_install_dir()):
        assert folder.is_relative_to(isolated_home), f"{folder} is outside the test home"
