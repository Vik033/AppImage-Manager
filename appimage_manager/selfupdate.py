# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Is there a newer AppImage Manager? Only asked when the user clicks "Check for updates".

The newest release is read from the project's GitHub releases. Its ``.deb`` is verified with the SHA-256
fingerprint GitHub publishes for every file before it is handed to the software center, which asks the
user to confirm the installation.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from . import WEBSITE, __version__, paths
from .updates import MAX_APPIMAGE_BYTES, MAX_JSON_BYTES, Client, RemoteFile, UpdateError

REPOSITORY = WEBSITE.removeprefix("https://github.com/")
_DEB_NAME = re.compile(r"appimage-manager_[0-9A-Za-z.+~-]+_all\.deb")


@dataclass(frozen=True)
class Release:
    version: str
    page: str  # human readable release page
    deb: RemoteFile | None  # None if the release has no (verifiable) package


def parse_version(text: str | None) -> tuple[int, ...] | None:
    match = re.match(r"v?(\d+(?:\.\d+)*)", text or "")
    return tuple(int(part) for part in match.group(1).split(".")) if match else None


def is_newer(candidate: str | None, current: str) -> bool:
    new, old = parse_version(candidate), parse_version(current)
    if new is None or old is None:
        return False
    size = max(len(new), len(old))
    return new + (0,) * (size - len(new)) > old + (0,) * (size - len(old))  # 1.0 equals 1.0.0


def install_kind(module_file: str | None = None) -> str:
    """``snap`` (updated by the store), ``deb`` (system package), ``user`` (install-user.sh) or ``source``."""
    if os.environ.get("SNAP"):
        return "snap"
    here = Path(module_file or __file__).resolve()
    if here.is_relative_to("/usr"):
        return "deb"
    if here.is_relative_to(paths.data_home() / "appimage-manager"):
        return "user"
    return "source"


def latest_release(client: Client, repository: str = REPOSITORY) -> Release:
    url = f"{client.github_api}/repos/{repository}/releases/latest"
    raw = client.read_limited(url, MAX_JSON_BYTES, accept="application/vnd.github+json")
    try:
        data = json.loads(raw)
        tag, page = data["tag_name"], data["html_url"]
        assets = data.get("assets") or []
        if not isinstance(tag, str) or not isinstance(page, str) or not isinstance(assets, list):
            raise TypeError
    except (ValueError, KeyError, TypeError) as exc:
        raise UpdateError("The update server sent an unexpected answer.") from exc

    deb = None
    for asset in assets:
        try:
            name, link, size = asset["name"], asset["browser_download_url"], int(asset["size"])
            algorithm, _, digest = str(asset.get("digest") or "").partition(":")
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if (isinstance(name, str) and _DEB_NAME.fullmatch(name) and isinstance(link, str)
                and algorithm == "sha256" and re.fullmatch(r"[0-9a-f]{64}", digest)
                and 0 < size <= MAX_APPIMAGE_BYTES):
            deb = RemoteFile(filename=name, url=link, length=size, digest=digest, algorithm="sha256")
            break
    return Release(version=tag.lstrip("v"), page=page, deb=deb)


def check(client: Client | None = None, current: str | None = None) -> Release | None:
    """The newer release, or ``None`` if this version is the newest (or the store updates it)."""
    if install_kind() == "snap":
        return None
    release = latest_release(client or Client())
    return release if is_newer(release.version, current or __version__) else None
