# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Find out whether an AppImage has a newer version, and download it.

Only runs when the user asks for it. AppImages may carry *update information*
(an ELF section ``.upd_info``) naming a ``.zsync`` file. Its small text header
holds the length and SHA-1 of the newest AppImage, so "is there an update?" is
simply "does my file's SHA-1 differ?" - no version numbers needed.

Safety: https only (also after redirects), size limits, a timeout, a neutral
User-Agent, and every download is checked against the published length and
SHA-1 before it is used. The AppImages themselves are not signed, so the
SHA-1 protects against damaged downloads, not against a hacked server.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import struct
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import __version__

USER_AGENT = f"AppImageManager/{__version__}"
TIMEOUT = 20  # seconds per network operation
MAX_HEADER_BYTES = 256 * 1024  # the .zsync header; the rest of the file is never read
MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_APPIMAGE_BYTES = 8 * 1024 ** 3
GITHUB_API = "https://api.github.com"


class UpdateError(Exception):
    """Something went wrong; the message is safe to show to the user."""


@dataclass(frozen=True)
class UpdateSource:
    kind: str  # "zsync" or "github"
    url: str = ""  # zsync: URL of the .zsync file
    user: str = ""  # github
    repo: str = ""
    tag: str = "latest"
    pattern: str = ""  # file name pattern of the .zsync asset


@dataclass(frozen=True)
class RemoteFile:
    filename: str
    url: str
    length: int
    digest: str  # hex fingerprint the server publishes
    algorithm: str = "sha1"  # .zsync files publish SHA-1, GitHub release assets SHA-256

    @property
    def host(self) -> str:
        return urllib.parse.urlsplit(self.url).hostname or ""


@dataclass(frozen=True)
class UpdateStatus:
    available: bool
    remote: RemoteFile


# --------------------------------------------------------------------------
# reading the update information embedded in the AppImage
# --------------------------------------------------------------------------

def read_update_info(path: Path) -> str | None:
    """The text in the ELF section ``.upd_info`` or ``None`` (no ELF / no section / empty)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(64)
            if head[:4] != b"\x7fELF" or head[5] not in (1, 2):
                return None
            e = "<" if head[5] == 1 else ">"
            if head[4] == 2:
                shoff = struct.unpack_from(e + "Q", head, 0x28)[0]
                shentsize, shnum, shstrndx = struct.unpack_from(e + "HHH", head, 0x3A)
                layout = e + "IIQQQQIIQQ"  # name, type, flags, addr, offset, size, ...
                off_i, size_i = 4, 5
            elif head[4] == 1:
                shoff = struct.unpack_from(e + "I", head, 0x20)[0]
                shentsize, shnum, shstrndx = struct.unpack_from(e + "HHH", head, 0x2E)
                layout = e + "IIIIIIIIII"
                off_i, size_i = 4, 5
            else:
                return None
            if not shnum or shstrndx >= shnum or shentsize < struct.calcsize(layout):
                return None
            fh.seek(shoff)
            table = fh.read(shentsize * shnum)
            if len(table) < shentsize * shnum:
                return None

            def section(i: int):
                return struct.unpack_from(layout, table, i * shentsize)

            names = section(shstrndx)
            fh.seek(names[off_i])
            strtab = fh.read(min(names[size_i], 1 << 20))
            for i in range(shnum):
                entry = section(i)
                end = strtab.find(b"\0", entry[0])
                if end != -1 and strtab[entry[0]:end] == b".upd_info":
                    fh.seek(entry[off_i])
                    data = fh.read(min(entry[size_i], 4096))
                    text = data.split(b"\0", 1)[0].decode("utf-8", "replace").strip()
                    return text or None
    except (OSError, struct.error):
        return None
    return None


def parse_source(info: str | None) -> UpdateSource | None:
    """Turn the update-information string into a source, or ``None`` if we cannot use it."""
    if not info:
        return None
    parts = [p.strip() for p in info.split("|")]
    if parts[0] == "zsync" and len(parts) == 2 and parts[1]:
        return UpdateSource("zsync", url=parts[1])
    if parts[0] == "gh-releases-zsync" and len(parts) == 5 and all(parts[1:]):
        _kind, user, repo, tag, pattern = parts
        if re.fullmatch(r"[A-Za-z0-9._-]+", user) and re.fullmatch(r"[A-Za-z0-9._-]+", repo):
            return UpdateSource("github", user=user, repo=repo, tag=tag, pattern=pattern)
    return None  # "guess", bintray (gone), unknown kinds


def find_source(path: Path) -> UpdateSource | None:
    return parse_source(read_update_info(path))


# --------------------------------------------------------------------------
# network
# --------------------------------------------------------------------------

class _StrictRedirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow_insecure: bool):
        self.allow_insecure = allow_insecure

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_scheme(newurl, self.allow_insecure)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _check_scheme(url: str, allow_insecure: bool) -> None:
    scheme = urllib.parse.urlsplit(url).scheme.lower()
    if scheme != "https" and not (allow_insecure and scheme == "http"):
        raise UpdateError("Only secure (https) connections are used.")


class Client:
    """Small HTTP client with the safety rules above. ``allow_insecure`` is for tests only."""

    def __init__(self, allow_insecure: bool = False, github_api: str = GITHUB_API):
        self.allow_insecure = allow_insecure
        self.github_api = github_api.rstrip("/")
        self._opener = urllib.request.build_opener(_StrictRedirects(allow_insecure))

    def open(self, url: str, accept: str = "*/*"):
        _check_scheme(url, self.allow_insecure)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
        try:
            return self._opener.open(request, timeout=TIMEOUT)
        except UpdateError:
            raise
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise UpdateError("The update server could not be reached.") from exc

    def read_limited(self, url: str, limit: int, accept: str = "*/*", stop_at_blank_line: bool = False) -> bytes:
        with self.open(url, accept) as response:
            data = b""
            try:
                while len(data) < limit:
                    chunk = response.read(min(16384, limit - len(data)))
                    if not chunk:
                        break
                    data += chunk
                    if stop_at_blank_line and (b"\n\n" in data or b"\r\n\r\n" in data):
                        break
            except OSError as exc:
                raise UpdateError("The update server could not be reached.") from exc
            return data

    # ---- what is the newest file? ----------------------------------------------

    def fetch_remote(self, source: UpdateSource) -> RemoteFile:
        if source.kind == "github":
            zsync_url = self._github_zsync_url(source)
        else:
            zsync_url = source.url
        _check_scheme(zsync_url, self.allow_insecure)
        header = self.read_limited(zsync_url, MAX_HEADER_BYTES, stop_at_blank_line=True)
        return parse_zsync_header(header, zsync_url, self.allow_insecure)

    def _github_zsync_url(self, source: UpdateSource) -> str:
        path = "latest" if source.tag == "latest" else f"tags/{urllib.parse.quote(source.tag, safe='')}"
        url = f"{self.github_api}/repos/{source.user}/{source.repo}/releases/{path}"
        raw = self.read_limited(url, MAX_JSON_BYTES, accept="application/vnd.github+json")
        try:
            assets = json.loads(raw)["assets"]
            candidates = [(a["name"], a["browser_download_url"]) for a in assets
                          if isinstance(a.get("name"), str) and isinstance(a.get("browser_download_url"), str)]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise UpdateError("The update server sent an unexpected answer.") from exc
        for name, link in candidates:
            if fnmatch.fnmatchcase(name, source.pattern) and name.endswith(".zsync"):
                return link
        raise UpdateError("No matching release was found.")


def parse_zsync_header(data: bytes, base_url: str, allow_insecure: bool = False) -> RemoteFile:
    """Read ``Filename``, ``Length``, ``SHA-1`` and ``URL`` from a .zsync header."""
    text = data.replace(b"\r\n", b"\n").split(b"\n\n", 1)[0].decode("utf-8", "replace")
    fields = {}
    for line in text.split("\n"):
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip().lower()] = value.strip()
    try:
        length = int(fields["length"])
        sha1 = fields["sha-1"].lower()
        filename = os.path.basename(fields.get("filename", "").replace("\\", "/"))
    except (KeyError, ValueError) as exc:
        raise UpdateError("The update server sent an unexpected answer.") from exc
    if not (0 < length <= MAX_APPIMAGE_BYTES) or not re.fullmatch(r"[0-9a-f]{40}", sha1):
        raise UpdateError("The update server sent an unexpected answer.")
    if not (fields.get("url") or filename):
        raise UpdateError("The update server sent an unexpected answer.")
    target = urllib.parse.urljoin(base_url, fields.get("url") or filename)
    if not filename:
        filename = os.path.basename(urllib.parse.urlsplit(target).path)
    _check_scheme(target, allow_insecure)
    if not filename.lower().endswith(".appimage"):
        filename += ".AppImage"
    return RemoteFile(filename=filename, url=target, length=length, digest=sha1)


# --------------------------------------------------------------------------
# checking and downloading
# --------------------------------------------------------------------------

_sha1_cache: dict[tuple[str, int, int], str] = {}


def file_sha1(path: Path) -> str:
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _sha1_cache:
        digest = hashlib.sha1()  # noqa: S324 - the .zsync format publishes SHA-1
        with open(path, "rb") as fh:
            while chunk := fh.read(1 << 20):
                digest.update(chunk)
        _sha1_cache[key] = digest.hexdigest()
    return _sha1_cache[key]


def check(path: Path, client: Client | None = None) -> UpdateStatus:
    """Compare the installed file with what the update server publishes."""
    source = find_source(path)
    if source is None:
        raise UpdateError("No update information found in this AppImage.")
    remote = (client or Client()).fetch_remote(source)
    try:
        available = file_sha1(path) != remote.digest
    except OSError as exc:
        raise UpdateError(exc.strerror or str(exc)) from exc
    return UpdateStatus(available=available, remote=remote)


def download(remote: RemoteFile, folder: Path, client: Client | None = None,
             progress: Callable[[float], None] | None = None,
             cancel: threading.Event | None = None) -> Path:
    """Download into ``folder`` (same filesystem as the target, so replacing is atomic).

    Returns the verified temporary file. Anything wrong (size, SHA-1, cancel) raises
    :class:`UpdateError` and leaves nothing behind.
    """
    client = client or Client()
    part = folder / f".{remote.filename}.part"
    if remote.algorithm not in ("sha1", "sha256"):
        raise UpdateError("The update server sent an unexpected answer.")
    digest = hashlib.new(remote.algorithm)
    received = 0
    try:
        with client.open(remote.url) as response, open(part, "wb") as out:
            while True:
                if cancel is not None and cancel.is_set():
                    raise UpdateError("The download was cancelled.")
                try:
                    chunk = response.read(256 * 1024)
                except OSError as exc:
                    raise UpdateError("The update server could not be reached.") from exc
                if not chunk:
                    break
                received += len(chunk)
                if received > remote.length:
                    raise UpdateError("The download is not complete or damaged.")
                digest.update(chunk)
                out.write(chunk)
                if progress:
                    progress(min(received / remote.length, 1.0))
        if received != remote.length or digest.hexdigest() != remote.digest:
            raise UpdateError("The download is not complete or damaged.")
        finished = part.with_name(part.name[:-5] + ".new")  # ".part" -> ".new"
        os.replace(part, finished)
        return finished
    except OSError as exc:
        raise UpdateError(exc.strerror or str(exc)) from exc
    finally:
        part.unlink(missing_ok=True)
