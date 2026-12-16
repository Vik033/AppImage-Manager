# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
import os
import stat
import subprocess
from pathlib import Path

import pytest

from appimage_manager import appimage, desktop, installer, paths
from conftest import build_appimage, make_png


def request(info, tmp_path, **kw):
    kw.setdefault("name", info.name)
    kw.setdefault("install_dir", tmp_path / "Apps")
    return installer.InstallRequest(info=info, **kw)


# ---- inspection -------------------------------------------------------------

def test_inspect_resolves_symlinks_inside_image(appimage):
    info = appimage_info = appimage_module_inspect(appimage)
    assert info.metadata_found
    assert info.name == "Test App"
    assert info.version == "1.2.3"
    assert info.field_code == "%U"
    assert info.categories == "Utility;Development;"
    assert info.icon_path and info.icon_path.read_bytes() == make_png()
    info.cleanup()


def appimage_module_inspect(p):
    return appimage.inspect(p)


def test_inspect_does_not_execute_or_chmod(appimage):
    appimage.chmod(0o644)
    info = appimage_module_inspect(appimage)
    assert stat.S_IMODE(appimage.stat().st_mode) == 0o644
    info.cleanup()


def test_inspect_without_icon_and_flat_layout(tmp_path):
    f = build_appimage(tmp_path / "Flat.AppImage", with_icon=False, symlinked=False)
    info = appimage_module_inspect(f)
    assert info.name == "Test App" and info.icon_path is None
    info.cleanup()


def test_not_an_appimage(tmp_path):
    f = tmp_path / "x.AppImage"
    f.write_text("hello")
    with pytest.raises(appimage.NotAnAppImage):
        appimage.inspect(f)


def test_plain_elf_still_installable_with_guessed_name():
    info = appimage.inspect(Path("/usr/bin/true").resolve())
    assert info.name and not info.metadata_found


@pytest.mark.parametrize("fname,expected", [
    ("UltiMaker-Cura-5.14.1-linux-X64.AppImage", "UltiMaker Cura"),
    ("kicad-10.2.0.8-x86_64.AppImage", "kicad"),
    ("Saber.AppImage", "Saber"),
    ("arduino-ide_nightly-20261213_Linux_64bit.AppImage", "arduino ide nightly 20261213"),
])
def test_guess_name(fname, expected):
    assert appimage.guess_name(Path(fname)) == expected


# ---- install / uninstall ----------------------------------------------------

def test_install_full_cycle(appimage, tmp_path):
    info = appimage_module_inspect(appimage)
    appimage.chmod(0o644)  # never executed before
    app = installer.install(request(info, tmp_path, move=True))

    dest = tmp_path / "Apps" / appimage.name
    assert dest.is_file() and os.access(dest, os.X_OK)
    assert not appimage.exists()  # moved
    assert app.desktop_file == paths.applications_dir() / "appimage-test-app.desktop"
    assert app.icon_path and app.icon_path.read_bytes() == make_png()

    entry = desktop.parse(app.desktop_file)
    assert entry["Name"] == "Test App" and entry["Name[de]"] == "Testanwendung"
    assert entry["Icon"] == str(app.icon_path)
    assert entry["Exec"] == f'"{dest}" %U'
    assert entry["StartupWMClass"] == "testapp"
    assert subprocess.run(["desktop-file-validate", str(app.desktop_file)],
                          capture_output=True, text=True).returncode == 0

    listed = installer.list_installed()
    assert [a.name for a in listed] == ["Test App"] and listed[0].appimage_path == dest

    installer.uninstall(listed[0])
    assert not dest.exists() and not app.desktop_file.exists() and not app.icon_path.exists()
    assert installer.list_installed() == []
    info.cleanup()


def test_copy_keeps_original(appimage, tmp_path):
    info = appimage_module_inspect(appimage)
    installer.install(request(info, tmp_path, move=False))
    assert appimage.exists() and (tmp_path / "Apps" / appimage.name).exists()
    info.cleanup()


def test_install_in_place(appimage, tmp_path):
    info = appimage_module_inspect(appimage)
    app = installer.install(request(info, tmp_path, install_dir=appimage.parent))
    assert appimage.exists() and app.appimage_path == appimage
    assert os.access(appimage, os.X_OK)
    info.cleanup()


def test_custom_and_no_icon(appimage, tmp_path):
    info = appimage_module_inspect(appimage)
    custom = tmp_path / "my.png"
    custom.write_bytes(make_png(32))
    app = installer.install(request(info, tmp_path, icon_mode="custom", custom_icon=custom, move=False))
    assert app.icon_path.read_bytes() == make_png(32)
    app2 = installer.install(request(info, tmp_path, icon_mode="none", move=False, overwrite=True))
    assert desktop.parse(app2.desktop_file)["Icon"] == installer.GENERIC_ICON
    assert app2.icon_path is None
    info.cleanup()


def test_bad_custom_icon_rejected(appimage, tmp_path):
    info = appimage_module_inspect(appimage)
    bad = tmp_path / "bad.png"
    bad.write_text("not an image")
    with pytest.raises(installer.InstallError):
        installer.install(request(info, tmp_path, icon_mode="custom", custom_icon=bad))
    assert not (tmp_path / "Apps" / appimage.name).exists()  # nothing half-installed
    info.cleanup()


def test_reinstall_requires_overwrite(appimage, tmp_path):
    info = appimage_module_inspect(appimage)
    installer.install(request(info, tmp_path, move=False))
    with pytest.raises(installer.AlreadyExists):
        installer.install(request(info, tmp_path, move=False))
    installer.install(request(info, tmp_path, move=False, overwrite=True))
    assert len(installer.list_installed()) == 1
    info.cleanup()


def test_update_to_new_filename_removes_old_version(tmp_path):
    old = build_appimage(tmp_path / "App-1.0.AppImage")
    new = build_appimage(tmp_path / "App-2.0.AppImage")
    i1, i2 = appimage_module_inspect(old), appimage_module_inspect(new)
    installer.install(request(i1, tmp_path, move=True))
    installer.install(request(i2, tmp_path, move=True, overwrite=True))
    assert sorted(p.name for p in (tmp_path / "Apps").iterdir()) == ["App-2.0.AppImage"]
    assert len(installer.list_installed()) == 1


def test_foreign_desktop_file_never_overwritten(appimage, tmp_path):
    foreign = paths.applications_dir() / "appimage-test-app.desktop"
    foreign.parent.mkdir(parents=True)
    foreign.write_text("[Desktop Entry]\nName=Mine\nType=Application\nExec=true\n")
    info = appimage_module_inspect(appimage)
    app = installer.install(request(info, tmp_path, move=False))
    assert app.desktop_file.name == "appimage-test-app-2.desktop"
    assert "Mine" in foreign.read_text()
    info.cleanup()


def test_uninstall_never_deletes_non_appimage(tmp_path):
    victim = tmp_path / "important.txt"
    victim.write_text("keep me")
    f = paths.applications_dir() / "appimage-evil.desktop"
    f.parent.mkdir(parents=True)
    f.write_text(f"[Desktop Entry]\nName=Evil\nType=Application\nExec=x\n"
                 f"{desktop.KEY_MANAGED}=true\n{desktop.KEY_PATH}={victim}\n"
                 f"{desktop.KEY_ICON}={victim}\n")
    (app,) = installer.list_installed()
    installer.uninstall(app)
    assert victim.exists() and not f.exists()


def test_uninstall_when_file_already_gone(appimage, tmp_path):
    info = appimage_module_inspect(appimage)
    app = installer.install(request(info, tmp_path))
    app.appimage_path.unlink()
    installer.uninstall(app)
    assert not app.desktop_file.exists()


def test_special_characters_in_path_and_name(tmp_path):
    f = build_appimage(tmp_path / 'We "ird$ `app` \\ 100%.AppImage')
    info = appimage_module_inspect(f)
    info.field_code = '%U'
    app = installer.install(request(info, tmp_path, name='Wéird "Name"; ü'))
    assert subprocess.run(["desktop-file-validate", str(app.desktop_file)],
                          capture_output=True, text=True).returncode == 0
    from gi.repository import GLib
    kf = GLib.KeyFile()
    kf.load_from_file(str(app.desktop_file), GLib.KeyFileFlags.NONE)
    ok, argv = GLib.shell_parse_argv(kf.get_string("Desktop Entry", "Exec"))
    # What a launcher sees after un-quoting must be the exact path.
    assert argv[0].replace("%%", "%") == str(app.appimage_path) and argv[1] == "%U"
    assert kf.get_string("Desktop Entry", "Name") == 'Wéird "Name"; ü'


def test_snap_real_home(monkeypatch, tmp_path):
    monkeypatch.setenv("SNAP_REAL_HOME", str(tmp_path / "real"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "snapdata"))
    assert paths.applications_dir() == tmp_path / "real/.local/share/applications"
