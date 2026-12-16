# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Update check: embedded update info, .zsync headers, downloads, replacing the file.

A real HTTP server on 127.0.0.1 plays the update server (the client is created with
``allow_insecure=True`` for that; the app itself never uses plain http).
"""

import hashlib
import json
import shutil
import socket
import subprocess
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from appimage_manager import installer, updates
from appimage_manager.updates import Client, UpdateError, UpdateSource
from conftest import build_appimage
from test_manage import external, fake_appimage, only_app

CC = shutil.which("gcc") or shutil.which("cc")
needs_cc = pytest.mark.skipif(CC is None, reason="needs a C compiler")


# ---- helpers ---------------------------------------------------------------------------

def elf_with_update_info(path: Path, info: str | None) -> Path:
    """A tiny real ELF executable with an ``.upd_info`` section, like appimagetool makes."""
    src = path.with_suffix(".c")
    section = (f'const char upd[1024] __attribute__((section(".upd_info"), used)) = "{info}";\n'
               if info is not None else "")
    src.write_text(section + "int main(void) { return 0; }\n")
    subprocess.run([CC, "-o", str(path), str(src)], check=True)
    return path


def zsync_header(filename: str, data: bytes, url: str | None = None, sha1: str | None = None,
                 length: int | None = None) -> bytes:
    head = (f"zsync: 0.6.2\nFilename: {filename}\nMTime: Mon, 01 Jan 2026 00:00:00 +0000\n"
            f"Blocksize: 2048\nLength: {len(data) if length is None else length}\nHash-Lengths: 1,2,3\n")
    if url is not None:
        head += f"URL: {url}\n"
    head += f"SHA-1: {sha1 or hashlib.sha1(data).hexdigest()}\n\n"
    return head.encode() + b"\x00binary-block-checksums" * 50


class FakeServer:
    def __init__(self):
        self.routes = {}
        self.requested = []  # every path that was asked for
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                outer.requested.append(self.path)
                route = outer.routes.get(self.path)
                if route is None:
                    self.send_error(404)
                    return
                status, body, headers = route
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def serve(self, path, body, status=200, headers=None):
        self.routes[path] = (status, body, headers or {})

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def server():
    s = FakeServer()
    yield s
    s.close()


@pytest.fixture
def client(server):
    return Client(allow_insecure=True, github_api=server.base)


NEW = b"\x7fELF" + b"new-version-bytes" * 200
OLD = b"\x7fELF" + b"old-version-bytes" * 200


# ---- update information inside the AppImage ------------------------------------------

@pytest.mark.parametrize("info,expected", [
    ("zsync|https://example.org/App.AppImage.zsync", UpdateSource("zsync", url="https://example.org/App.AppImage.zsync")),
    ("gh-releases-zsync|owner|repo|latest|App-*-x86_64.AppImage.zsync",
     UpdateSource("github", user="owner", repo="repo", tag="latest", pattern="App-*-x86_64.AppImage.zsync")),
    ("gh-releases-zsync|owner|repo|v1.2|*.zsync", UpdateSource("github", "", "owner", "repo", "v1.2", "*.zsync")),
    ("guess", None),                                    # placeholder some tools write
    ("", None),
    (None, None),
    ("bintray-zsync|a|b|c|d", None),                    # service is gone
    ("zsync|", None),
    ("gh-releases-zsync|owner|repo|latest", None),      # incomplete
    ("gh-releases-zsync|ow ner|repo|latest|*.zsync", None),   # not a valid GitHub name
    ("gh-releases-zsync|../x|repo|latest|*.zsync", None),
])
def test_parse_source(info, expected):
    assert updates.parse_source(info) == expected


@needs_cc
def test_read_update_info_from_a_real_elf(tmp_path):
    f = elf_with_update_info(tmp_path / "A.AppImage", "zsync|https://example.org/a.zsync")
    assert updates.read_update_info(f) == "zsync|https://example.org/a.zsync"
    assert updates.find_source(f) == UpdateSource("zsync", url="https://example.org/a.zsync")


@needs_cc
def test_elf_without_section_and_non_elf(tmp_path):
    assert updates.read_update_info(elf_with_update_info(tmp_path / "B.AppImage", None)) is None
    text = tmp_path / "t.AppImage"
    text.write_text("hello")
    assert updates.read_update_info(text) is None
    assert updates.read_update_info(tmp_path / "missing") is None
    assert updates.read_update_info(Path("/usr/bin/true").resolve()) is None  # a real ELF, no section


def test_truncated_elf_does_not_crash(tmp_path):
    f = tmp_path / "x.AppImage"
    f.write_bytes(b"\x7fELF\x02\x01\x01" + b"\0" * 40)
    assert updates.read_update_info(f) is None


# ---- .zsync header ---------------------------------------------------------------------------

def test_header_fields_and_relative_url():
    data = b"x" * 10
    remote = updates.parse_zsync_header(zsync_header("App-2.0.AppImage", data, url="App-2.0.AppImage"),
                                        "https://example.org/dl/App-2.0.AppImage.zsync")
    assert remote.filename == "App-2.0.AppImage"
    assert remote.url == "https://example.org/dl/App-2.0.AppImage"
    assert remote.length == 10 and remote.digest == hashlib.sha1(data).hexdigest()
    assert remote.host == "example.org"


def test_header_without_url_uses_filename_next_to_the_zsync_file():
    remote = updates.parse_zsync_header(zsync_header("App.AppImage", b"abc"), "https://example.org/x/App.AppImage.zsync")
    assert remote.url == "https://example.org/x/App.AppImage"


def test_header_filename_cannot_escape_the_folder():
    remote = updates.parse_zsync_header(zsync_header("../../etc/evil", b"abc", url="https://e.org/f"), "https://e.org/z")
    assert remote.filename == "evil.AppImage"


@pytest.mark.parametrize("data", [
    b"zsync: 0.6.2\nFilename: a\n\n",                                          # no length / sha
    zsync_header("a.AppImage", b"abc", sha1="nothex"),
    zsync_header("a.AppImage", b"abc", sha1="A" * 41),
    zsync_header("a.AppImage", b"abc", length=0),
    zsync_header("a.AppImage", b"abc", length=-5),
    zsync_header("a.AppImage", b"abc", length=10 ** 13),                       # absurdly large
    b"Length: abc\nSHA-1: " + b"a" * 40 + b"\n\n",
    b"",
    b"\x00\xff\xfe garbage",
    b"Length: 3\nSHA-1: " + b"a" * 40 + b"\n\n",                               # neither filename nor url
])
def test_bad_headers_are_rejected(data):
    with pytest.raises(UpdateError):
        updates.parse_zsync_header(data, "https://example.org/a.zsync")


def test_header_pointing_to_plain_http_is_rejected():
    with pytest.raises(UpdateError, match="secure"):
        updates.parse_zsync_header(zsync_header("a.AppImage", b"abc", url="http://example.org/a"), "https://example.org/z")


# ---- checking --------------------------------------------------------------------------------

@needs_cc
def test_update_available_and_up_to_date(server, client, tmp_path):
    f = elf_with_update_info(tmp_path / "App.AppImage", f"zsync|{server.base}/App.zsync")
    local = f.read_bytes()
    server.serve("/App.zsync", zsync_header("App-2.0.AppImage", NEW, url="App-2.0.AppImage"))
    status = updates.check(f, client)
    assert status.available and status.remote.filename == "App-2.0.AppImage"
    assert status.remote.url == f"{server.base}/App-2.0.AppImage"

    server.serve("/App.zsync", zsync_header("App.AppImage", local))   # the server now offers what we have
    assert updates.check(f, client).available is False


def test_check_without_update_info_says_so(tmp_path, client):
    f = fake_appimage(tmp_path / "Plain.AppImage")
    with pytest.raises(UpdateError, match="No update information"):
        updates.check(f, client)


@needs_cc
def test_github_releases_source(server, client, tmp_path):
    f = elf_with_update_info(tmp_path / "App.AppImage", "gh-releases-zsync|owner|repo|latest|App-*-x86_64.AppImage.zsync")
    assets = [
        {"name": "App-2.0-x86_64.AppImage", "browser_download_url": f"{server.base}/dl/App-2.0-x86_64.AppImage"},
        {"name": "Other-2.0.zsync", "browser_download_url": f"{server.base}/dl/Other.zsync"},
        {"name": "App-2.0-x86_64.AppImage.zsync", "browser_download_url": f"{server.base}/dl/App-2.0-x86_64.AppImage.zsync"},
        {"name": 5, "browser_download_url": None},                                  # junk is skipped
    ]
    server.serve("/repos/owner/repo/releases/latest", json.dumps({"assets": assets}).encode())
    server.serve("/dl/App-2.0-x86_64.AppImage.zsync", zsync_header("App-2.0-x86_64.AppImage", NEW, url="App-2.0-x86_64.AppImage"))
    status = updates.check(f, client)
    assert status.available and status.remote.url == f"{server.base}/dl/App-2.0-x86_64.AppImage"


@needs_cc
def test_github_tag_and_no_matching_asset(server, client, tmp_path):
    f = elf_with_update_info(tmp_path / "App.AppImage", "gh-releases-zsync|owner|repo|continuous|App-*.zsync")
    server.serve("/repos/owner/repo/releases/tags/continuous",
                 json.dumps({"assets": [{"name": "readme.txt", "browser_download_url": f"{server.base}/r"}]}).encode())
    with pytest.raises(UpdateError, match="No matching release"):
        updates.check(f, client)


@needs_cc
@pytest.mark.parametrize("body", [b"not json", b"[]", b'{"assets": 5}', b'{"nothing": 1}'])
def test_github_answers_that_make_no_sense(server, client, tmp_path, body):
    f = elf_with_update_info(tmp_path / "App.AppImage", "gh-releases-zsync|owner|repo|latest|*.zsync")
    server.serve("/repos/owner/repo/releases/latest", body)
    with pytest.raises(UpdateError):
        updates.check(f, client)


@needs_cc
def test_server_errors_become_friendly_messages(server, client, tmp_path):
    f = elf_with_update_info(tmp_path / "App.AppImage", f"zsync|{server.base}/missing.zsync")
    with pytest.raises(UpdateError, match="could not be reached"):    # 404
        updates.check(f, client)


@needs_cc
def test_unreachable_server(tmp_path):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nobody listens here any more
    f = elf_with_update_info(tmp_path / "App.AppImage", f"zsync|http://127.0.0.1:{port}/a.zsync")
    with pytest.raises(UpdateError, match="could not be reached"):
        updates.check(f, Client(allow_insecure=True))


def test_huge_header_is_cut_off_instead_of_read_completely(server, client):
    server.serve("/big.zsync", b"X: y\n" * 200_000)   # ~800 kB without a blank line
    with pytest.raises(UpdateError):
        client.fetch_remote(UpdateSource("zsync", url=f"{server.base}/big.zsync"))


def test_plain_http_is_refused_by_default():
    with pytest.raises(UpdateError, match="secure"):
        Client().fetch_remote(UpdateSource("zsync", url="http://example.org/a.zsync"))


def test_redirect_to_plain_http_is_refused_but_https_is_followed():
    handler = updates._StrictRedirects(allow_insecure=False)
    request = urllib.request.Request("https://example.org/a")
    with pytest.raises(UpdateError, match="secure"):
        handler.redirect_request(request, None, 302, "Found", {}, "http://evil.example/a")
    assert handler.redirect_request(request, None, 302, "Found", {}, "https://cdn.example.org/a") is not None


def test_file_sha1_follows_changes(tmp_path):
    f = tmp_path / "a.AppImage"
    f.write_bytes(b"one")
    first = updates.file_sha1(f)
    assert first == hashlib.sha1(b"one").hexdigest() and updates.file_sha1(f) == first
    f.write_bytes(b"two!")
    assert updates.file_sha1(f) == hashlib.sha1(b"two!").hexdigest()


# ---- downloading -----------------------------------------------------------------------------

def remote_for(server, data=NEW, name="App-2.0.AppImage", **kw):
    server.serve(f"/{name}", kw.pop("served", data))
    return updates.RemoteFile(filename=name, url=f"{server.base}/{name}",
                              length=kw.get("length", len(data)), digest=kw.get("sha1", hashlib.sha1(data).hexdigest()))


def test_download_verifies_and_leaves_one_file(server, client, tmp_path):
    tmp_path = tmp_path / "dl"
    tmp_path.mkdir()
    seen = []
    out = updates.download(remote_for(server), tmp_path, client, progress=seen.append)
    assert out.read_bytes() == NEW and out.parent == tmp_path
    assert sorted(p.name for p in tmp_path.iterdir()) == [out.name]          # no .part left
    assert seen and seen == sorted(seen) and seen[-1] == 1.0


@pytest.mark.parametrize("what", ["wrong-content", "too-short", "too-long", "wrong-sha"])
def test_damaged_downloads_are_rejected_without_leftovers(server, client, tmp_path, what):
    tmp_path = tmp_path / "dl"
    tmp_path.mkdir()
    served = {"wrong-content": b"\x7fELF" + b"Z" * (len(NEW) - 4), "too-short": NEW[:-10],
              "too-long": NEW + b"extra", "wrong-sha": NEW}[what]
    remote = remote_for(server, NEW, served=served, sha1="0" * 40 if what == "wrong-sha" else hashlib.sha1(NEW).hexdigest())
    with pytest.raises(UpdateError, match="not complete or damaged"):
        updates.download(remote, tmp_path, client)
    assert list(tmp_path.iterdir()) == []


def test_cancelled_download_leaves_nothing(server, client, tmp_path):
    tmp_path = tmp_path / "dl"
    tmp_path.mkdir()
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(UpdateError, match="cancelled"):
        updates.download(remote_for(server), tmp_path, client, cancel=cancel)
    assert list(tmp_path.iterdir()) == []


def test_download_404_and_unwritable_folder(server, client, tmp_path):
    remote = updates.RemoteFile("Gone.AppImage", f"{server.base}/gone", 10, "0" * 40)
    with pytest.raises(UpdateError):
        updates.download(remote, tmp_path, client)
    with pytest.raises(UpdateError):
        updates.download(remote_for(server), tmp_path / "no-such-folder", client)


# ---- replacing the installed file ---------------------------------------------------------------

def new_version_file(folder: Path, content=NEW) -> Path:
    f = folder / ".App.AppImage.new"
    f.write_bytes(content)
    f.chmod(0o644)
    return f


def test_replace_same_name_keeps_everything_else(tmp_path):
    f, img, icon = external(tmp_path, exec_tpl='env FOO=1 "{p}" --no-sandbox %U')
    img.write_bytes(OLD)
    new = new_version_file(img.parent)
    app = installer.replace_appimage(only_app(), new, img.name)
    assert img.read_bytes() == NEW and not new.exists()
    assert (img.stat().st_mode & 0o111) != 0                                 # executable
    assert [p.name for p in img.parent.iterdir()] == [img.name]            # no backup left over
    assert app.appimage_path == img and app.managed
    assert app.exec.prefix == ["env", "FOO=1"] and app.exec.options == ["--no-sandbox"] and app.exec.field_code == "%U"
    assert app.name == "Saber" and app.icon_value == str(icon)


def test_replace_with_new_name_removes_the_old_file(tmp_path):
    f, img, icon = external(tmp_path, exec_tpl='"{p}" --foo')
    new = new_version_file(img.parent)
    app = installer.replace_appimage(only_app(), new, "Saber-2.0.AppImage")
    assert app.appimage_path == img.parent / "Saber-2.0.AppImage" and not img.exists()
    assert app.exec.program == str(app.appimage_path) and app.exec.options == ["--foo"]
    text = f.read_text()
    assert str(img) not in text                                   # no line points at the old file any more
    assert f'Exec="{app.appimage_path}" --new' in text             # the [Desktop Action] follows the file


def test_replace_takes_the_version_from_the_new_file(tmp_path):
    f, img, icon = external(tmp_path)
    new = build_appimage(tmp_path / "built.AppImage")        # its desktop file says version 1.2.3
    moved = new.rename(img.parent / ".App.AppImage.new")
    assert installer.replace_appimage(only_app(), moved, "Saber-2.0.AppImage").version == "1.2.3"


def test_replace_refuses_existing_target_and_non_appimage(tmp_path):
    f, img, icon = external(tmp_path)
    img.write_bytes(OLD)
    other = fake_appimage(img.parent / "Saber-2.0.AppImage")
    new = new_version_file(img.parent)
    with pytest.raises(installer.InstallError, match="already exists"):
        installer.replace_appimage(only_app(), new, "Saber-2.0.AppImage")
    junk = img.parent / ".junk.new"
    junk.write_text("not an elf")
    with pytest.raises(installer.InstallError, match="not a valid AppImage"):
        installer.replace_appimage(only_app(), junk, "Saber.AppImage")
    assert img.read_bytes() == OLD and other.exists()                         # nothing was touched


@pytest.mark.parametrize("new_name", ["Saber.AppImage", "Saber-2.0.AppImage"])
def test_replace_is_rolled_back_when_the_entry_cannot_be_written(tmp_path, monkeypatch, new_name):
    f, img, icon = external(tmp_path)
    img.write_bytes(OLD)
    before = f.read_text()
    new = new_version_file(img.parent)

    def boom(*a, **k):
        raise OSError(13, "Permission denied")
    monkeypatch.setattr(installer, "_write_atomic", boom)
    with pytest.raises(installer.InstallError):
        installer.replace_appimage(only_app(), new, new_name)
    assert img.read_bytes() == OLD and f.read_text() == before               # the old version is back
    assert not (img.parent / "Saber-2.0.AppImage").exists()
    assert not any(p.name.endswith(".bak") for p in img.parent.iterdir())


def test_replace_entry_without_launch_info_is_refused(tmp_path):
    f, img, icon = external(tmp_path)
    app = only_app()
    app.exec = None
    with pytest.raises(installer.InstallError):
        installer.replace_appimage(app, new_version_file(img.parent), "Saber.AppImage")
