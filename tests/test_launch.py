# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Started applications must not inherit a snap's library paths."""

import time

import gi
import pytest

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from appimage_manager.launch import launch_context  # noqa: E402


def run_and_dump_env(tmp_path):
    out = tmp_path / "env.txt"
    script = tmp_path / "Dump.AppImage"
    script.write_text(f"#!/bin/sh\nenv > {out}\n")
    script.chmod(0o755)
    entry = tmp_path / "dump.desktop"
    entry.write_text(f"[Desktop Entry]\nType=Application\nName=Dump\nExec={script}\n")
    info = Gio.DesktopAppInfo.new_from_filename(str(entry))
    info.launch_uris_as_manager([], launch_context(), GLib.SpawnFlags.SEARCH_PATH, None, None, None, None)
    for _ in range(100):
        if out.exists() and out.read_text():
            break
        time.sleep(0.05)
    return dict(l.split("=", 1) for l in out.read_text().splitlines() if "=" in l)


def test_snap_library_paths_are_not_inherited(tmp_path, monkeypatch):
    monkeypatch.setenv("SNAP", "/snap/appimage-manager/1")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/snap/appimage-manager/1/usr/lib")
    monkeypatch.setenv("PYTHONPATH", "/snap/appimage-manager/1/lib")
    monkeypatch.setenv("MY_OTHER_SETTING", "kept")
    env = run_and_dump_env(tmp_path)
    assert "LD_LIBRARY_PATH" not in env and "PYTHONPATH" not in env
    assert env.get("MY_OTHER_SETTING") == "kept"  # only the library variables are dropped


def test_outside_a_snap_the_environment_is_passed_on_unchanged(tmp_path, monkeypatch):
    monkeypatch.delenv("SNAP", raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/custom/lib")
    assert run_and_dump_env(tmp_path).get("LD_LIBRARY_PATH") == "/opt/custom/lib"
