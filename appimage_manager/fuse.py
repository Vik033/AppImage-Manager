# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Does an AppImage need FUSE 2 that this computer does not have?

Older AppImages (the classic "type 2" runtime) load ``libfuse.so.2`` when they start; on newer
Ubuntu/Debian releases that library is not installed by default and the app silently does not start.
The runtime is the ELF part in front of the file system image and contains the library's name as text,
so we can tell without running anything. Newer runtimes bring their own FUSE and are not flagged.
"""

from __future__ import annotations

import ctypes
import re
import shutil
import subprocess
from pathlib import Path

from .appimage import NotAnAppImage, check_appimage

LIBRARY = "libfuse.so.2"
_RUNTIME_LIMIT = 4 * 1024 * 1024
_cache: dict[tuple[str, int, int], bool] = {}


def needs_libfuse2(path: Path) -> bool:
    """Does the runtime of this AppImage load ``libfuse.so.2``? (cached per file)"""
    try:
        st = path.stat()
    except OSError:
        return False
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _cache:
        result = False
        try:
            _type, offset, _kind = check_appimage(path)
            with open(path, "rb") as fh:
                result = LIBRARY.encode() in fh.read(min(offset or _RUNTIME_LIMIT, _RUNTIME_LIMIT))
        except (NotAnAppImage, OSError):
            pass
        _cache[key] = result
    return _cache[key]


def libfuse2_available() -> bool:
    try:
        ctypes.CDLL(LIBRARY)
        return True
    except OSError:
        return False


def is_missing(path: Path) -> bool:
    """True if the app needs FUSE 2 and it is not installed."""
    return needs_libfuse2(path) and not libfuse2_available()


def _apt_has(package: str) -> bool:
    tool = shutil.which("apt-cache")
    if not tool:
        return False
    try:
        out = subprocess.run([tool, "policy", package], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    match = re.search(r"Candidate:\s*(\S+)", out)
    return bool(match) and match.group(1) != "(none)"


def _os_release() -> dict[str, str]:
    try:
        text = Path("/etc/os-release").read_text()
    except OSError:
        return {}
    return {k: v.strip().strip('"') for k, _, v in (line.partition("=") for line in text.splitlines()) if k}


def install_command(os_release: dict[str, str] | None = None) -> str | None:
    """The terminal command that installs FUSE 2 on this system, or ``None`` if unknown."""
    info = _os_release() if os_release is None else os_release
    ids = {info.get("ID", "")} | set(info.get("ID_LIKE", "").split())
    if ids & {"debian", "ubuntu"}:
        # Ubuntu 24.04 and newer renamed the package (64-bit time_t transition)
        return "sudo apt install " + ("libfuse2t64" if _apt_has("libfuse2t64") else "libfuse2")
    if ids & {"fedora", "rhel", "centos"}:
        return "sudo dnf install fuse-libs"
    if ids & {"arch"}:
        return "sudo pacman -S fuse2"
    if ids & {"suse", "opensuse"}:
        return "sudo zypper install libfuse2"
    return None
