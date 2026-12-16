# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Looking for a newer AppImage Manager (GitHub releases)."""

import hashlib
import json

import pytest

from appimage_manager import paths, selfupdate, updates
from appimage_manager.updates import Client, UpdateError
from test_updates import FakeServer

DEB = b"!<arch>\ndebian-binary   fake package content" * 40


@pytest.fixture
def server():
    s = FakeServer()
    yield s
    s.close()


@pytest.fixture
def client(server):
    return Client(allow_insecure=True, github_api=server.base)


def release_json(server, tag="v0.2.0", assets=None, **extra):
    deb = {"name": "appimage-manager_0.2.0_all.deb", "browser_download_url": f"{server.base}/dl/appimage-manager_0.2.0_all.deb",
           "size": len(DEB), "digest": "sha256:" + hashlib.sha256(DEB).hexdigest()}
    body = {"tag_name": tag, "html_url": "https://github.com/Vik033/AppImage-Manager/releases/tag/" + tag,
            "assets": [deb] if assets is None else assets, **extra}
    server.serve("/repos/Vik033/AppImage-Manager/releases/latest", json.dumps(body).encode())


@pytest.mark.parametrize("candidate,current,expected", [
    ("v0.2.0", "0.1.0", True), ("0.2.0", "0.1.0", True), ("0.10.0", "0.9.0", True), ("1.0.0", "0.99.9", True),
    ("0.1.1", "0.1.0", True), ("0.1.0", "0.1.0", False), ("v0.1.0", "0.1.0", False), ("0.0.9", "0.1.0", False),
    ("1.0", "1.0.0", False), ("1.0.1", "1.0", True),                 # missing parts count as 0
    ("0.2.0-rc1", "0.1.0", True),                                     # suffixes are ignored
    ("latest", "0.1.0", False), ("", "0.1.0", False), (None, "0.1.0", False), ("0.2.0", "garbage", False),
])
def test_is_newer(candidate, current, expected):
    assert selfupdate.is_newer(candidate, current) is expected


def test_latest_release_reads_version_page_and_verified_package(server, client):
    release_json(server)
    release = selfupdate.latest_release(client)
    assert release.version == "0.2.0" and release.page.endswith("/tag/v0.2.0")
    assert release.deb.filename == "appimage-manager_0.2.0_all.deb" and release.deb.algorithm == "sha256"
    assert release.deb.length == len(DEB) and release.deb.digest == hashlib.sha256(DEB).hexdigest()


@pytest.mark.parametrize("assets", [
    [],                                                                                    # no package at all
    [{"name": "notes.txt", "browser_download_url": "https://x/y", "size": 5, "digest": "sha256:" + "a" * 64}],
    [{"name": "appimage-manager_0.2.0_all.deb", "browser_download_url": "https://x/y", "size": 5}],        # no digest
    [{"name": "appimage-manager_0.2.0_all.deb", "browser_download_url": "https://x/y", "size": 5, "digest": "sha1:" + "a" * 40}],
    [{"name": "appimage-manager_0.2.0_all.deb", "browser_download_url": "https://x/y", "size": 5, "digest": "sha256:xyz"}],
    [{"name": "appimage-manager_0.2.0_all.deb", "browser_download_url": "https://x/y", "size": 0, "digest": "sha256:" + "a" * 64}],
    [{"name": "../evil_all.deb", "browser_download_url": "https://x/y", "size": 5, "digest": "sha256:" + "a" * 64}],
    [{"name": "appimage-manager_0.2.0_all.deb;rm -rf", "browser_download_url": "https://x/y", "size": 5, "digest": "sha256:" + "a" * 64}],
    ["junk", 5, None, {"name": 7}],
])
def test_a_package_without_a_usable_fingerprint_is_not_offered(server, client, assets):
    release_json(server, assets=assets)
    assert selfupdate.latest_release(client).deb is None


@pytest.mark.parametrize("body", [b"not json", b"[]", b'{"tag_name": 5}', b'{"html_url": "x"}', b'{"tag_name": "v1", "html_url": "x", "assets": 3}'])
def test_unexpected_answers_become_friendly_errors(server, client, body):
    server.serve("/repos/Vik033/AppImage-Manager/releases/latest", body)
    with pytest.raises(UpdateError):
        selfupdate.latest_release(client)


def test_no_release_yet_or_server_down(server, client):
    with pytest.raises(UpdateError, match="could not be reached"):        # 404: repository has no release
        selfupdate.latest_release(client)


def test_check_returns_only_newer_releases(server, client, monkeypatch):
    monkeypatch.delenv("SNAP", raising=False)
    release_json(server, tag="v0.2.0")
    assert selfupdate.check(client, current="0.1.0").version == "0.2.0"
    assert selfupdate.check(client, current="0.2.0") is None
    assert selfupdate.check(client, current="0.3.0") is None


def test_snap_installs_are_left_to_the_store(server, client, monkeypatch):
    monkeypatch.setenv("SNAP", "/snap/appimage-manager/1")
    release_json(server, tag="v9.0.0")
    assert selfupdate.check(client, current="0.1.0") is None
    assert server.requested == []                                      # the store updates it: nothing is asked


@pytest.mark.parametrize("module_file,expected", [
    ("/usr/lib/python3/dist-packages/appimage_manager/selfupdate.py", "deb"),
    ("/usr/local/lib/python3.12/dist-packages/appimage_manager/selfupdate.py", "deb"),
    ("/somewhere/else/AppImage-Manager/appimage_manager/selfupdate.py", "source"),
])
def test_install_kind_from_location(monkeypatch, module_file, expected):
    monkeypatch.delenv("SNAP", raising=False)
    assert selfupdate.install_kind(module_file) == expected


def test_install_kind_for_the_user_install_and_snap(monkeypatch, isolated_home):
    monkeypatch.delenv("SNAP", raising=False)
    inside = paths.data_home() / "appimage-manager/appimage_manager/selfupdate.py"
    inside.parent.mkdir(parents=True)
    inside.write_text("")
    assert selfupdate.install_kind(str(inside)) == "user"
    monkeypatch.setenv("SNAP", "/snap/x/1")
    assert selfupdate.install_kind(str(inside)) == "snap"


def test_the_package_is_downloaded_and_verified_with_sha256(server, client, tmp_path):
    release_json(server)
    server.serve("/dl/appimage-manager_0.2.0_all.deb", DEB)
    folder = tmp_path / "dl"
    folder.mkdir()
    out = updates.download(selfupdate.latest_release(client).deb, folder, client)
    assert out.read_bytes() == DEB


def test_a_changed_package_is_rejected(server, client, tmp_path):
    release_json(server)
    server.serve("/dl/appimage-manager_0.2.0_all.deb", bytes(reversed(DEB)))     # same length, other content
    folder = tmp_path / "dl"
    folder.mkdir()
    with pytest.raises(UpdateError, match="not complete or damaged"):
        updates.download(selfupdate.latest_release(client).deb, folder, client)
    assert list(folder.iterdir()) == []


def test_unknown_hash_algorithms_are_refused(tmp_path):
    bad = updates.RemoteFile("a.deb", "https://example.org/a.deb", 5, "0" * 32, algorithm="md5")
    with pytest.raises(UpdateError):
        updates.download(bad, tmp_path)
