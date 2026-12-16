# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""FUSE 2 detection and the default-program setting."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from appimage_manager import APP_ID, fuse

ROOT = Path(__file__).resolve().parent.parent
CC = shutil.which("gcc") or shutil.which("cc")
needs_cc = pytest.mark.skipif(CC is None, reason="needs a C compiler")


def elf_with_text(path: Path, text: str | None) -> Path:
    src = path.with_suffix(".c")
    literal = f'const char mark[] = "{text}";\n' if text else ""
    src.write_text(literal + "int main(void) { return 0; }\n")
    subprocess.run([CC, "-o", str(path), str(src)], check=True)
    return path


@needs_cc
def test_runtime_that_loads_libfuse2_is_detected(tmp_path):
    assert fuse.needs_libfuse2(elf_with_text(tmp_path / "Old.AppImage", "libfuse.so.2")) is True
    assert fuse.needs_libfuse2(elf_with_text(tmp_path / "New.AppImage", None)) is False


def test_non_elf_and_missing_files_are_not_flagged(tmp_path):
    f = tmp_path / "x.AppImage"
    f.write_text("libfuse.so.2 but not an ELF file")
    assert fuse.needs_libfuse2(f) is False
    assert fuse.needs_libfuse2(tmp_path / "missing.AppImage") is False


def test_real_looking_appimage_without_the_name_is_not_flagged(appimage):
    assert fuse.needs_libfuse2(appimage) is False        # built from /usr/bin/true + SquashFS


@needs_cc
def test_is_missing_needs_both_conditions(tmp_path, monkeypatch):
    f = elf_with_text(tmp_path / "Old.AppImage", "libfuse.so.2")
    monkeypatch.setattr(fuse, "libfuse2_available", lambda: True)
    assert fuse.is_missing(f) is False
    monkeypatch.setattr(fuse, "libfuse2_available", lambda: False)
    assert fuse.is_missing(f) is True
    assert fuse.is_missing(elf_with_text(tmp_path / "New.AppImage", None)) is False


def test_libfuse2_available_follows_the_loader(monkeypatch):
    import ctypes
    monkeypatch.setattr(ctypes, "CDLL", lambda name: object())
    assert fuse.libfuse2_available() is True

    def fail(name):
        raise OSError("cannot open shared object file")
    monkeypatch.setattr(ctypes, "CDLL", fail)
    assert fuse.libfuse2_available() is False


@pytest.mark.parametrize("info,t64,expected", [
    ({"ID": "ubuntu", "ID_LIKE": "debian"}, True, "sudo apt install libfuse2t64"),
    ({"ID": "ubuntu"}, False, "sudo apt install libfuse2"),
    ({"ID": "linuxmint", "ID_LIKE": "ubuntu debian"}, True, "sudo apt install libfuse2t64"),
    ({"ID": "debian"}, False, "sudo apt install libfuse2"),
    ({"ID": "fedora"}, False, "sudo dnf install fuse-libs"),
    ({"ID": "rocky", "ID_LIKE": "rhel centos fedora"}, False, "sudo dnf install fuse-libs"),
    ({"ID": "arch"}, False, "sudo pacman -S fuse2"),
    ({"ID": "manjaro", "ID_LIKE": "arch"}, False, "sudo pacman -S fuse2"),
    ({"ID": "opensuse-tumbleweed", "ID_LIKE": "opensuse suse"}, False, "sudo zypper install libfuse2"),
    ({"ID": "nixos"}, False, None),
    ({}, False, None),
])
def test_install_command_for_common_systems(monkeypatch, info, t64, expected):
    monkeypatch.setattr(fuse, "_apt_has", lambda package: t64 and package == "libfuse2t64")
    assert fuse.install_command(info) == expected


def test_apt_has_reads_the_candidate_line(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/apt-cache")

    def fake_run(cmd, **kw):
        out = {"libfuse2t64": "libfuse2t64:\n  Installed: (none)\n  Candidate: 2.9.9-8.1\n",
               "gone": "gone:\n  Installed: (none)\n  Candidate: (none)\n",
               "unknown": ""}[cmd[-1]]
        return subprocess.CompletedProcess(cmd, 0, stdout=out)
    monkeypatch.setattr(subprocess, "run", fake_run)
    assert fuse._apt_has("libfuse2t64") is True
    assert fuse._apt_has("gone") is False and fuse._apt_has("unknown") is False


# ---- default program for AppImages (runs in a separate process with its own folders) -------------

DESKTOP = f"""[Desktop Entry]
Type=Application
Name=AppImage Manager
Exec=true %f
MimeType=application/vnd.appimage;application/x-iso9660-appimage;
"""

PROBE = """
import json, sys
from appimage_manager import mimedefault as m
steps = {"before": (m.available(), m.is_default())}
if m.available():
    m.set_default(); steps["after_set"] = m.is_default()
    m.reset(); steps["after_reset"] = m.is_default()
print(json.dumps(steps))
"""


def run_probe(tmp_path, with_desktop_file):
    home = tmp_path / "h"
    (home / ".local/share/applications").mkdir(parents=True)
    if with_desktop_file:
        (home / f".local/share/applications/{APP_ID}.desktop").write_text(DESKTOP)
    env = dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(home / ".local/share"),
               XDG_CONFIG_HOME=str(home / ".config"), XDG_DATA_DIRS=str(tmp_path / "nodirs"),
               PYTHONPATH=str(ROOT))
    out = subprocess.run([sys.executable, "-c", PROBE], env=env, capture_output=True, text=True, cwd=tmp_path)
    assert out.returncode == 0, out.stderr
    import json
    return json.loads(out.stdout.strip().splitlines()[-1]), home


def test_default_program_can_be_set_and_reset(tmp_path):
    steps, home = run_probe(tmp_path, with_desktop_file=True)
    assert steps == {"before": [True, False], "after_set": True, "after_reset": False}


def test_default_program_is_unavailable_without_an_installed_menu_entry(tmp_path):
    steps, home = run_probe(tmp_path, with_desktop_file=False)
    assert steps == {"before": [False, False]}
