# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Inspect an AppImage *without running it*.

A type-2 AppImage is an ELF runtime with a SquashFS image appended. The offset
of that image is the end of the ELF section header table. We hand the offset to
``unsquashfs`` and pull out only the few files we need (desktop entry, icon).
Nothing from the image is ever executed, so this also works for files that have
never been made executable.
"""

from __future__ import annotations

import contextlib
import os
import posixpath
import re
import stat
import shutil
import struct
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import desktop

ICON_EXTENSIONS = (".png", ".svg", ".xpm")
# Files that only exist in Electron (Chromium) based apps.
ELECTRON_MARKERS = {"chrome-sandbox", "chrome_crashpad_handler", "libffmpeg.so"}
MAX_ICON_BYTES = 8 * 1024 * 1024
_SQUASHFS_MAGICS = (b"hsqs", b"sqsh")
_DWARFS_MAGIC = b"DWARFS"


class NotAnAppImage(Exception):
    """The chosen file is not (or does not look like) an AppImage."""


@dataclass
class AppImageInfo:
    path: Path
    name: str
    comment: str = ""
    version: str = ""
    categories: str = ""
    startup_wm_class: str = ""
    mime_types: str = ""
    field_code: str = ""
    extra_desktop: dict[str, str] = field(default_factory=dict)  # localized names etc.
    icon_path: Path | None = None  # temporary copy, valid until cleanup()
    metadata_found: bool = False
    preview_limited: bool = False  # image format we cannot read (e.g. DwarFS)
    is_electron: bool = False  # needs --no-sandbox where unprivileged user namespaces are blocked
    _tmp: tempfile.TemporaryDirectory | None = None

    def cleanup(self) -> None:
        if self._tmp is not None:
            self._tmp.cleanup()
            self._tmp = None
            self.icon_path = None


# --------------------------------------------------------------------------
# ELF / SquashFS helpers
# --------------------------------------------------------------------------

def check_appimage(path: Path) -> tuple[int | None, int | None, str | None]:
    """Return ``(appimage_type, image_offset, image_kind)``.

    ``image_kind`` is ``"squashfs"``, ``"dwarfs"`` or ``None`` (unknown / type 1).
    Raises :class:`NotAnAppImage` if the file is not even an ELF binary.
    """
    try:
        with open(path, "rb") as fh:
            head = fh.read(64)
            if head[:4] != b"\x7fELF":
                raise NotAnAppImage("not an ELF executable")
            app_type = head[10] if head[8:10] == b"AI" and head[10] in (1, 2) else None
            offset, kind = None, None
            if app_type != 1 and len(head) >= 64:
                offset = _elf_end(head)
                if offset is not None:
                    fh.seek(offset)
                    magic = fh.read(6)
                    if magic[:4] in _SQUASHFS_MAGICS:
                        kind = "squashfs"
                    elif magic == _DWARFS_MAGIC:
                        kind = "dwarfs"
                    else:
                        offset = None
            return app_type, offset, kind
    except OSError as exc:
        raise NotAnAppImage(str(exc)) from exc


def _elf_end(head: bytes) -> int | None:
    bits, endian = head[4], head[5]
    e = "<" if endian == 1 else ">" if endian == 2 else None
    if e is None:
        return None
    if bits == 2:
        shoff = struct.unpack_from(e + "Q", head, 0x28)[0]
        shentsize, shnum = struct.unpack_from(e + "HH", head, 0x3A)
    elif bits == 1:
        shoff = struct.unpack_from(e + "I", head, 0x20)[0]
        shentsize, shnum = struct.unpack_from(e + "HH", head, 0x2E)
    else:
        return None
    return shoff + shentsize * shnum


class _SquashRoot:
    """Lazily extracts single files of the image into a temp dir.

    Symlinks inside the image (very common: ``/app.desktop -> usr/share/...``)
    are resolved *inside the image*, never against the host filesystem.
    """

    def __init__(self, appimage: Path, offset: int, dest: Path):
        self.appimage, self.offset, self._dest = appimage, offset, dest
        self._tool = shutil.which("unsquashfs")

    @property
    def dest(self) -> Path:
        return self._dest

    @property
    def available(self) -> bool:
        return self._tool is not None

    def extract(self, patterns: list[str]) -> None:
        if not self._tool:
            return
        patterns = [p for p in patterns if p and not p.startswith("-")]
        if not patterns:
            return
        try:
            subprocess.run(
                [self._tool, "-o", str(self.offset), "-n", "-f", "-d", str(self.dest),
                 str(self.appimage), *patterns],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, timeout=60, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass

    def fetch(self, relpath: str, max_hops: int = 6) -> Path | None:
        """Extract ``relpath`` (following in-image symlinks) and return the real file."""
        rel = posixpath.normpath(relpath.lstrip("/"))
        for _ in range(max_hops):
            if rel.startswith("..") or rel == ".":
                return None
            local = self.dest / rel
            if not (local.exists() or local.is_symlink()):
                self.extract([rel])
                local = self.dest / rel  # the output folder may have appeared just now
            root = self.dest.resolve()
            if not local.is_symlink():
                if not local.is_file():
                    return None
                if not local.resolve().is_relative_to(root):
                    return None
                return local
            target = local.readlink().as_posix()
            if target.startswith("/"):
                rel = posixpath.normpath(target.lstrip("/"))
            else:
                rel = posixpath.normpath(posixpath.join(posixpath.dirname(rel), target))
        return None

    def contains_basename(self, names: set[str], timeout: float = 20.0) -> bool:
        """Is there a file with one of these names anywhere in the image?

        Streams the file listing and stops at the first hit, so even images
        with tens of thousands of files take a few milliseconds.
        """
        if not self._tool:
            return False
        try:
            proc = subprocess.Popen(
                [self._tool, "-o", str(self.offset), "-l", str(self.appimage)],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                text=True, errors="replace")
        except OSError:
            return False
        timer = threading.Timer(timeout, proc.kill)
        timer.start()
        try:
            return any(posixpath.basename(line.rstrip("\n")) in names for line in proc.stdout)
        finally:
            timer.cancel()
            proc.kill()
            proc.wait()
            proc.stdout.close()

    def find_root(self, suffixes: tuple[str, ...]) -> list[str]:
        """Names of root-level entries (files *or* symlinks) with given suffixes."""
        names = []
        try:
            for entry in self.dest.iterdir():
                if entry.name.lower().endswith(suffixes):
                    names.append(entry.name)
        except OSError:
            pass
        return sorted(names)


class _RuntimeRoot(_SquashRoot):
    """Reads files by asking the AppImage's *own runtime* to extract them.

    Needed for images we cannot parse ourselves (DwarFS, ``uruntime``). This
    **executes the runtime part of the file** (not the app), so it is only used
    after the user agreed. ``--appimage-extract PATTERN`` writes into the
    current directory: ``./AppDir`` (uruntime) or ``./squashfs-root`` (classic).
    """

    def __init__(self, appimage: Path, work: Path):
        super().__init__(appimage, 0, work)
        self.work = work

    @property
    def available(self) -> bool:
        return True

    @property
    def dest(self) -> Path:
        for name in ("AppDir", "squashfs-root"):
            d = self.work / name
            if d.is_dir() and not d.is_symlink():
                return d
        return self.work / "AppDir"

    def extract(self, patterns: list[str]) -> None:
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.work), "TMPDIR": str(self.work), "LANG": "C.UTF-8"}
        for pattern in patterns:  # the runtime takes one pattern per call
            if not pattern or pattern.startswith("-") or ".." in pattern.split("/"):
                continue
            try:
                subprocess.run(
                    [os.path.abspath(self.appimage), "--appimage-extract", pattern],
                    cwd=self.work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, timeout=60, check=False, start_new_session=True)
            except (OSError, subprocess.TimeoutExpired):
                pass

    def contains_basename(self, names: set[str], timeout: float = 20.0) -> bool:
        return False  # the runtime cannot list files


@contextlib.contextmanager
def _temporarily_executable(path: Path):
    """Give the file the execute bit for a moment (the runtime must be started),
    then restore the original mode. Yields ``False`` if that is not possible."""
    mode = path.stat().st_mode
    changed = False
    if not os.access(path, os.X_OK):
        try:
            path.chmod(mode | stat.S_IXUSR)
            changed = True
        except OSError:
            yield False
            return
    try:
        yield True
    finally:
        if changed:
            try:
                path.chmod(mode)
            except OSError:
                pass


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def guess_name(path: Path) -> str:
    """Human readable fallback name derived from the file name."""
    stem = re.sub(r"\.appimage$", "", path.name, flags=re.I)
    stem = re.sub(r"[-_.](x86[_-]64|amd64|x64|aarch64|arm64|i386|linux\w*|appimage)\b.*$", "", stem, flags=re.I)
    stem = re.sub(r"[-_. ]v?\d+(\.\d+)+.*$", "", stem)  # drop version suffix
    stem = re.sub(r"[-_.]+", " ", stem).strip()
    return stem or path.stem


_electron_cache: dict[tuple[str, int, int], bool] = {}


def is_electron(path: Path) -> bool:
    """Is this AppImage an Electron app? (cached per file, size and mtime)"""
    try:
        st = path.stat()
    except OSError:
        return False
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _electron_cache:
        result = False
        try:
            _type, offset, kind = check_appimage(path)
            if kind == "squashfs" and offset is not None:
                result = _SquashRoot(path, offset, Path(".")).contains_basename(ELECTRON_MARKERS)
        except NotAnAppImage:
            pass
        _electron_cache[key] = result
    return _electron_cache[key]


def _valid_icon(path: Path) -> bool:
    try:
        if path.stat().st_size > MAX_ICON_BYTES:
            return False
        with open(path, "rb") as fh:
            head = fh.read(512)
    except OSError:
        return False
    if head.startswith(b"\x89PNG\r\n\x1a\n") or head.lstrip().startswith(b"/* XPM */"):
        return True
    return b"<svg" in head or (head.lstrip().startswith(b"<?xml") and path.suffix.lower() == ".svg")


def inspect(path: Path | str) -> AppImageInfo:
    """Read name, icon, … of an AppImage. Never raises for missing metadata."""
    path = Path(path)
    if not path.is_file():
        raise NotAnAppImage("file not found")
    _type, offset, kind = check_appimage(path)

    info = AppImageInfo(path=path, name=guess_name(path))
    if kind != "squashfs" or offset is None:
        # DwarFS, type 1 or unknown layout: installing works, just no preview.
        info.preview_limited = True
        return info

    tmp = tempfile.TemporaryDirectory(prefix="appimage-manager-")
    info._tmp = tmp
    root = _SquashRoot(path, offset, Path(tmp.name))
    if not root.available:
        return info
    _read_details(info, root)
    return info


def inspect_with_runtime(path: Path | str) -> AppImageInfo:
    """Like :func:`inspect`, but lets the AppImage's own runtime extract the files.

    Works for DwarFS images. **Runs code from the file** (its extractor, not the
    app), so call it only after the user confirmed. The file's mode is restored.
    """
    path = Path(path)
    if not path.is_file():
        raise NotAnAppImage("file not found")
    check_appimage(path)  # at least an ELF binary
    info = AppImageInfo(path=path, name=guess_name(path))
    info._tmp = tempfile.TemporaryDirectory(prefix="appimage-manager-")
    try:
        with _temporarily_executable(path) as runnable:
            if runnable:
                _read_details(info, _RuntimeRoot(path, Path(info._tmp.name)), detect_electron=False)
    except OSError as exc:
        raise NotAnAppImage(str(exc)) from exc
    info.preview_limited = not info.metadata_found
    return info


def _read_details(info: AppImageInfo, root: _SquashRoot, detect_electron: bool = True) -> None:
    """Fill ``info`` from the desktop entry and icon found through ``root``."""
    root.extract(["*.desktop", ".DirIcon", "*.png", "*.svg", "*.xpm"])
    if detect_electron:
        info.is_electron = root.contains_basename(ELECTRON_MARKERS)

    entry = {}
    for name in root.find_root((".desktop",)):
        real = root.fetch(name)
        if real:
            entry = desktop.parse(real)
            if entry:
                break

    if entry:
        info.metadata_found = True
        info.name = desktop.unescape(entry.get("Name", "")) or info.name
        info.comment = desktop.unescape(entry.get("Comment", ""))
        info.version = entry.get("X-AppImage-Version", "")
        info.categories = entry.get("Categories", "")
        info.startup_wm_class = entry.get("StartupWMClass", "")
        m = re.search(r"%[fFuU]", entry.get("Exec", ""))
        info.field_code = m.group(0) if m else ""
        if info.field_code:
            info.mime_types = entry.get("MimeType", "")
        info.extra_desktop = {
            k: v for k, v in entry.items()
            if re.fullmatch(r"(Name|GenericName|Comment|Keywords)\[[A-Za-z_@.]+\]", k)
        }

    info.icon_path = _find_icon(root, entry.get("Icon", ""))


def _find_icon(root: _SquashRoot, icon_key: str) -> Path | None:
    candidates: list[str] = []
    if icon_key and "/" not in icon_key:
        candidates += [icon_key + ext for ext in ICON_EXTENSIONS]
        if icon_key.lower().endswith(ICON_EXTENSIONS):
            candidates.append(icon_key)
    candidates.append(".DirIcon")
    candidates += root.find_root(ICON_EXTENSIONS)
    seen = set()
    for cand in candidates:
        if cand in seen:
            continue
        seen.add(cand)
        real = root.fetch(cand)
        if real and _valid_icon(real):
            return real
    return None
