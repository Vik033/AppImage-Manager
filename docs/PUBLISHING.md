# Publishing AppImage Manager

Status: the **source is published on GitHub**; the **snap draft in `snap/snapcraft.yaml` has not been built or
tested yet** (no `snapcraft` was available when it was written). Everything below is the plan to get there.

## 0. Releases are automatic

Push a tag such as `v0.1.1`. The workflow `release.yml` runs the tests, builds the `.deb` and creates the GitHub
release; its text is the matching section of `CHANGELOG.md` (see `scripts/release-notes.py`) plus install help.
So write the changelog section first, **then** tag.

GitHub only shows a preview picture when you upload it by hand: *Settings → General → Social preview → Edit →
Upload an image* and choose `data/social-preview.png` (re-create it with `python3 scripts/make_social_preview.py`).
Also fill in the repository *About* box (description and topics) there.

## 1. Build and test the snap (no local snapcraft needed)

The workflow `.github/workflows/snap.yml` builds the snap on a GitHub runner, installs it and starts it once
under a virtual display. It runs when files in `snap/` change, or by hand (*Actions → Snap → Run workflow*). If
a step fails, the error text is attached to the run as an annotation. Download the finished `.snap` from the
run's *Artifacts* if you want to try it yourself.

To build it on your own computer instead:

```bash
sudo snap install snapcraft --classic
snapcraft                                   # builds in a container (LXD or Multipass)
sudo snap install ./appimage-manager_*.snap --dangerous --classic
appimage-manager
```

Things to verify, because the draft is a best guess:

- the window opens (GTK 4 / libadwaita / PyGObject found: `PYTHONPATH`, `GI_TYPELIB_PATH`, `LD_LIBRARY_PATH`)
- the app icon and name show up in the menu
- installing an AppImage writes to the *real* `~/.local/share/applications` (classic snaps keep the real `$HOME`)
- an AppImage started from the app does not inherit the snap's library paths (the app drops them, see `launch.py`)
- name and icon are read (`unsquashfs` is found) and the German UI works

When it works, change `grade: devel` to `grade: stable` (stable/candidate channels need it).

## 2. Register and upload

```bash
snapcraft login
snapcraft register appimage-manager          # the name must be unique; pick another one if it is taken
snapcraft upload --release=edge appimage-manager_*.snap
```

Store listing: icon comes from `snapcraft.yaml`, summary/description/version from the metainfo file, and
up to five screenshots (PNG, max. 2 MB) are uploaded on the listing page. Use the ones in `data/screenshots/`
(`python3 scripts/make_screenshots.py` re-creates them).

## 3. Classic confinement

A strict snap cannot do what this app is for: it writes menu entries to `~/.local/share/applications` (the
`home` interface excludes hidden folders), writes into folders the user picks, and starts arbitrary
executables. So the snap declares `confinement: classic`, which the store only allows after a manual review.
Approval is **not guaranteed**; reviewers have turned down requests from very new apps and suggested to try
again once the project has matured.

Before asking, test what strict confinement can do (the forum expects that you tried), e.g. with
`snappy-debug`, and note what fails. Then post in the forum's *store-requests* category:

> **Classic confinement request: appimage-manager**
>
> - **Name:** appimage-manager
> - **Description:** Desktop app (GTK 4 / libadwaita) to install and manage AppImages: it copies the AppImage
>   to a folder of the user's choice, creates the application-menu entry and icon, and can later change or
>   remove them.
> - **Snapcraft.yaml:** https://github.com/Vik033/AppImage-Manager/blob/main/snap/snapcraft.yaml
> - **Upstream:** https://github.com/Vik033/AppImage-Manager (I am the author)
> - **Why strict does not work:** it has to create and delete `.desktop` files and icons under
>   `~/.local/share/applications` and `~/.local/share/` (hidden folders, not covered by `home`), write into
>   arbitrary user-chosen folders, and execute arbitrary host AppImages. `personal-files` would need a
>   fixed list of paths, but the install folder is chosen by the user. *(Replace with the results of your own
>   strict test.)*

If the request is declined, the app is still available from the repository, and a `.deb` or Flatpak are
alternatives that do not need this review.

## 4. Publishing a release with the .deb (what beginners download)

1. Make sure the versions agree (see the checklist below) and `python3 -m pytest` passes.
2. Tag and push: `git tag v0.1.0 && git push origin v0.1.0`.
3. The workflow `.github/workflows/release.yml` runs the tests, builds the `.deb` and creates the GitHub
   release with the file attached. (That workflow has not run yet. If it fails, open the repository's *Actions*
   tab, or build locally with `scripts/build-deb.sh` and attach `dist/*.deb` on *Releases → Draft a new release*.)
4. The README's *Download* link always points to the latest release.

## 5. Release checklist

- [ ] version in `appimage_manager/__init__.py`, `pyproject.toml` and the metainfo `<release>` agree
- [ ] `python3 -m pytest` passes
- [ ] `appstreamcli validate --no-net data/io.github.vik033.AppImageManager.metainfo.xml` passes
- [ ] `desktop-file-validate data/io.github.vik033.AppImageManager.desktop` passes
- [ ] screenshots are up to date
- [ ] tag the release on GitHub (`git tag v0.1.0`)
