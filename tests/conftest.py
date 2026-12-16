# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Shared fixtures: a synthetic but structurally real AppImage."""

import shutil
import struct
import subprocess
import zlib
from pathlib import Path

import pytest

DESKTOP = """[Desktop Entry]
Type=Application
Name=Test App
Name[de]=Testanwendung
Comment=A tiny test application
Exec=AppRun %U
Icon=testapp
Categories=Utility;Development;
StartupWMClass=testapp
MimeType=text/plain;
X-AppImage-Version=1.2.3
"""


def make_png(size=16) -> bytes:
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\xff\x80\x00\xff" * size for _ in range(size))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def build_appimage(dest: Path, desktop_text=DESKTOP, with_icon=True, symlinked=True, electron=False) -> Path:
    work = dest.parent / (dest.name + ".appdir")
    (work / "usr/share/applications").mkdir(parents=True)
    (work / "usr/share/icons/hicolor/256x256/apps").mkdir(parents=True)
    (work / "AppRun").write_text("#!/bin/sh\nexit 0\n")
    (work / "AppRun").chmod(0o755)
    if symlinked:  # layout used by most real AppImages
        (work / "usr/share/applications/testapp.desktop").write_text(desktop_text)
        (work / "testapp.desktop").symlink_to("usr/share/applications/testapp.desktop")
    else:
        (work / "testapp.desktop").write_text(desktop_text)
    if electron:  # marker files of Electron/Chromium apps
        (work / "usr/lib/testapp").mkdir(parents=True)
        (work / "usr/lib/testapp/chrome-sandbox").write_bytes(b"x")
    if with_icon:
        (work / "usr/share/icons/hicolor/256x256/apps/testapp.png").write_bytes(make_png())
        (work / "testapp.png").symlink_to("usr/share/icons/hicolor/256x256/apps/testapp.png")
        (work / ".DirIcon").symlink_to("testapp.png")

    # ELF "runtime": any ELF file cut right after its section header table.
    elf = Path(shutil.which("true")).resolve().read_bytes()
    shoff = struct.unpack_from("<Q", elf, 0x28)[0]
    shentsize, shnum = struct.unpack_from("<HH", elf, 0x3A)
    runtime = bytearray(elf[: shoff + shentsize * shnum])
    runtime[8:11] = b"AI\x02"
    squash = dest.parent / (dest.name + ".squashfs")
    subprocess.run(["mksquashfs", str(work), str(squash), "-noappend", "-quiet", "-no-progress"],
                   check=True, stdout=subprocess.DEVNULL)
    dest.write_bytes(bytes(runtime) + squash.read_bytes())
    shutil.rmtree(work)
    squash.unlink()
    return dest


@pytest.fixture
def appimage(tmp_path):
    d = tmp_path / "Downloads"
    d.mkdir()
    return build_appimage(d / "TestApp-1.2.3-x86_64.AppImage")


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Never touch the real home directory in tests."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    # Every XDG folder must point into the throw-away home. A developer's (or a CI runner's) own
    # XDG_CONFIG_HOME would otherwise receive the settings files that the tests write.
    monkeypatch.setenv("XDG_DATA_HOME", str(home / ".local/share"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(home / ".cache"))
    monkeypatch.setenv("XDG_STATE_HOME", str(home / ".local/state"))
    monkeypatch.delenv("SNAP_REAL_HOME", raising=False)
    return home
