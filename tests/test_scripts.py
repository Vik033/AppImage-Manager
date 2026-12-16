# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""The install scripts and the .deb package, run for real in throw-away folders."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APP_ID = "io.github.vik033.AppImageManager"
needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
needs_dpkg = pytest.mark.skipif(shutil.which("dpkg-deb") is None, reason="needs dpkg-deb")


def run(args, env, check=True, cwd=None):
    return subprocess.run(args, env=env, capture_output=True, text=True, check=check, cwd=cwd)


@pytest.fixture
def user_env(tmp_path):
    home = tmp_path / "userhome"
    home.mkdir()
    env = dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(home / ".local/share"),
               XDG_CONFIG_HOME=str(home / ".config"))
    env.pop("SNAP_REAL_HOME", None)
    return env, home


@needs_bash
def test_user_install_puts_everything_in_place_and_uninstalls_cleanly(user_env):
    env, home = user_env
    out = run(["bash", str(ROOT / "scripts/install-user.sh")], env).stdout
    assert "installed" in out
    data = home / ".local/share"
    desktop_file = data / f"applications/{APP_ID}.desktop"
    launcher = home / ".local/bin/appimage-manager"
    assert desktop_file.is_file() and launcher.is_file() and os.access(launcher, os.X_OK)
    assert (data / f"icons/hicolor/scalable/apps/{APP_ID}.svg").is_file()
    assert (data / f"metainfo/{APP_ID}.metainfo.xml").is_file()
    assert (data / "appimage-manager/appimage_manager/ui.py").is_file()
    assert not list((data / "appimage-manager").rglob("__pycache__"))
    exec_line = next(l for l in desktop_file.read_text().splitlines() if l.startswith("Exec="))
    assert exec_line == f'Exec="{launcher}" %f'          # full path: works even without ~/.local/bin in PATH
    if shutil.which("desktop-file-validate"):
        run(["desktop-file-validate", str(desktop_file)], env)
    # the launcher really finds the installed code
    probe = run(["python3", "-c", "import appimage_manager, sys; print(appimage_manager.__file__)"],
                dict(env, PYTHONPATH=str(data / "appimage-manager")), cwd=home)   # not inside the repo!
    assert str(data / "appimage-manager") in probe.stdout

    run(["bash", str(ROOT / "scripts/install-user.sh")], env)           # installing again is fine (update)
    run(["bash", str(ROOT / "scripts/install-user.sh"), "--uninstall"], env)
    left = [p for p in home.rglob("*") if p.is_file() and p.name not in ("mimeinfo.cache", "icon-theme.cache")]
    assert left == []


@needs_bash
def test_user_install_explains_missing_dependencies(user_env, tmp_path):
    env, home = user_env
    fake = tmp_path / "fakebin"
    fake.mkdir()
    (fake / "python3").write_text("#!/bin/sh\nexit 1\n")
    (fake / "python3").chmod(0o755)
    result = run(["bash", str(ROOT / "scripts/install-user.sh")], dict(env, PATH=f"{fake}:/usr/bin:/bin"), check=False)
    assert result.returncode == 1
    assert "apt install python3-gi" in result.stderr and "dnf install" in result.stderr
    assert not (home / ".local").exists()                              # nothing was installed


@needs_dpkg
def test_deb_package_is_complete_and_clean(tmp_path):
    env = dict(os.environ, DIST_DIR=str(tmp_path / "dist"))
    run(["bash", str(ROOT / "scripts/build-deb.sh")], env)
    (deb,) = (tmp_path / "dist").glob("appimage-manager_*_all.deb")
    info = run(["dpkg-deb", "-f", str(deb)], env).stdout
    version = next(l.split(": ")[1] for l in info.splitlines() if l.startswith("Version:"))
    assert version == (ROOT / "appimage_manager/__init__.py").read_text().split('__version__ = "')[1].split('"')[0]
    depends = next(l for l in info.splitlines() if l.startswith("Depends:"))
    for needed in ("python3-gi", "gir1.2-gtk-4.0", "gir1.2-adw-1 (>= 1.5)", "squashfs-tools"):
        assert needed in depends

    listing = run(["dpkg-deb", "-c", str(deb)], env).stdout
    for path in (f"./usr/share/applications/{APP_ID}.desktop", f"./usr/share/metainfo/{APP_ID}.metainfo.xml",
                 f"./usr/share/icons/hicolor/scalable/apps/{APP_ID}.svg", "./usr/bin/appimage-manager",
                 "./usr/share/doc/appimage-manager/copyright"):
        assert path in listing
    assert "__pycache__" not in listing and "/tests/" not in listing and ".pyc" not in listing
    assert all("root/root" in l for l in listing.splitlines())          # no personal user name inside the package

    extracted = tmp_path / "x"
    run(["dpkg-deb", "-x", str(deb), str(extracted)], env)
    assert (extracted / "usr/bin/appimage-manager").read_text().startswith("#!/usr/bin/python3")
    assert os.access(extracted / "usr/bin/appimage-manager", os.X_OK)
    if shutil.which("desktop-file-validate"):
        run(["desktop-file-validate", str(extracted / f"usr/share/applications/{APP_ID}.desktop")], env)
    code = run(["python3", "-c", "import appimage_manager.ui"],
               dict(env, PYTHONPATH=str(extracted / "usr/lib/python3/dist-packages")), check=False, cwd=tmp_path)
    assert code.returncode == 0, code.stderr


def test_release_notes_contain_the_changelog_and_beginner_install_help():
    out = run(["python3", str(ROOT / "scripts/release-notes.py"), "v0.1.0"], dict(os.environ)).stdout
    assert out.startswith("## What's new in 0.1.0")
    assert "Update check on request" in out                      # a line from CHANGELOG.md
    assert "appimage-manager_0.1.0_all.deb" in out and "Double-click" in out


def test_release_notes_for_an_unknown_version_still_explain_the_installation():
    out = run(["python3", str(ROOT / "scripts/release-notes.py"), "9.9.9"], dict(os.environ)).stdout
    assert "AppImage Manager 9.9.9" in out and "Double-click" in out
