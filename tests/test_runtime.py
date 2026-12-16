# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Reading DwarFS-style AppImages through the AppImage's own runtime.

A tiny compiled "runtime" imitates ``--appimage-extract PATTERN`` (writes ./AppDir
like uruntime does), so no real DwarFS image is needed.
"""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from appimage_manager import appimage
from conftest import DESKTOP, make_png

CC = shutil.which("gcc") or shutil.which("cc")
pytestmark = pytest.mark.skipif(CC is None, reason="needs a C compiler to build the fake runtime")

C_SOURCE = r"""
#include <stdio.h>
#include <unistd.h>
int main(int argc, char **argv) {
    char helper[4096];
    snprintf(helper, sizeof helper, "%s.sh", argv[0]);
    char *args[] = {"sh", helper, argv[0], argc > 1 ? argv[1] : "", argc > 2 ? argv[2] : "", NULL};
    execv("/bin/sh", args);
    return 127;
}
"""

HELPER = """#!/bin/sh
self="$1"; cmd="$2"; pat="$3"
content="$self.content"
echo "$pat|HOME=$HOME|SECRET=${SECRET_TOKEN:-unset}|CWD=$PWD" >> "$content.log"
[ "$cmd" = "--appimage-extract" ] || exit 2
dest="$PWD/AppDir"; mkdir -p "$dest"
cd "$content" || exit 3
for f in $pat; do
  if [ -e "$f" ] || [ -L "$f" ]; then cp -a --parents "$f" "$dest"; fi
done
"""


def build_fake(path: Path, with_content=True, desktop=DESKTOP) -> Path:
    src = path.with_suffix(".c")
    src.write_text(C_SOURCE)
    subprocess.run([CC, "-o", str(path), str(src)], check=True)
    Path(str(path) + ".sh").write_text(HELPER)
    content = Path(str(path) + ".content")
    if with_content:
        (content / "usr/share/applications").mkdir(parents=True)
        (content / "usr/share/icons/hicolor/256x256/apps").mkdir(parents=True)
        (content / "usr/share/applications/testapp.desktop").write_text(desktop)
        (content / "testapp.desktop").symlink_to("usr/share/applications/testapp.desktop")  # like real images
        (content / "usr/share/icons/hicolor/256x256/apps/testapp.png").write_bytes(make_png())
        (content / ".DirIcon").symlink_to("usr/share/icons/hicolor/256x256/apps/testapp.png")
    else:
        content.mkdir()
    return path


def log(path: Path) -> list[str]:
    f = Path(str(path) + ".content.log")
    return f.read_text().splitlines() if f.exists() else []


def test_reads_desktop_entry_and_icon_through_symlinks(tmp_path):
    img = build_fake(tmp_path / "Fake.AppImage")
    info = appimage.inspect_with_runtime(img)
    assert info.metadata_found and not info.preview_limited
    assert (info.name, info.version, info.field_code) == ("Test App", "1.2.3", "%U")
    assert info.categories == "Utility;Development;"
    assert info.icon_path and info.icon_path.read_bytes() == make_png()
    assert info.is_electron is False  # the runtime cannot list files
    info.cleanup()


def test_file_without_exec_bit_works_and_mode_is_restored(tmp_path):
    img = build_fake(tmp_path / "Fake.AppImage")
    img.chmod(0o644)
    info = appimage.inspect_with_runtime(img)
    assert info.metadata_found
    assert stat.S_IMODE(img.stat().st_mode) == 0o644
    info.cleanup()


def test_nothing_found_means_limited_preview(tmp_path):
    img = build_fake(tmp_path / "Empty.AppImage", with_content=False)
    info = appimage.inspect_with_runtime(img)
    assert not info.metadata_found and info.preview_limited and info.icon_path is None
    assert info.name  # still a name guessed from the file name
    info.cleanup()


def test_not_an_elf_is_rejected_before_anything_runs(tmp_path):
    f = tmp_path / "script.AppImage"
    f.write_text("#!/bin/sh\ntouch " + str(tmp_path / "pwned") + "\n")
    f.chmod(0o755)
    with pytest.raises(appimage.NotAnAppImage):
        appimage.inspect_with_runtime(f)
    assert not (tmp_path / "pwned").exists()


def test_missing_file(tmp_path):
    with pytest.raises(appimage.NotAnAppImage):
        appimage.inspect_with_runtime(tmp_path / "nope.AppImage")


def test_runs_with_clean_environment_in_its_own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_TOKEN", "hunter2")
    monkeypatch.chdir(tmp_path)
    img = build_fake(tmp_path / "Fake.AppImage")
    info = appimage.inspect_with_runtime(img)
    calls = log(img)
    assert calls and all("SECRET=unset" in c for c in calls)      # environment is not passed on
    assert all(f"HOME={info._tmp.name}" in c for c in calls)       # HOME is the scratch folder
    assert not (tmp_path / "AppDir").exists()                      # nothing written to our cwd
    info.cleanup()


def test_dangerous_patterns_never_reach_the_runtime(tmp_path):
    img = build_fake(tmp_path / "Fake.AppImage")
    root = appimage._RuntimeRoot(img, tmp_path / "work")
    (tmp_path / "work").mkdir()
    root.extract(["../etc/passwd", "--appimage-extract-and-run", "a/../../b", "ok.desktop"])
    assert [c.split("|")[0] for c in log(img)] == ["ok.desktop"]


def test_runtime_that_fails_does_not_crash_us(tmp_path):
    img = build_fake(tmp_path / "Fake.AppImage")
    Path(str(img) + ".sh").write_text("#!/bin/sh\nexit 1\n")
    info = appimage.inspect_with_runtime(img)
    assert info.preview_limited and not info.metadata_found
    info.cleanup()
