# Contributing

Thanks for helping! Bug reports and ideas are welcome via [issues](https://github.com/Vik033/AppImage-Manager/issues/new/choose).

## Run it and test it

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 squashfs-tools desktop-file-utils gcc appstream
python3 -m appimage_manager
python3 -m pytest
```

The tests build small throw-away AppImages and never touch your real home folder.

## Good to know

- The **core** (`appimage.py`, `desktop.py`, `installer.py`, `updates.py`) has no GTK dependency; the interface is
  `ui.py`, `ui_common.py`, `edit_dialog.py` and `update_dialog.py`.
- **Every user-visible text** is written in English and needs a German translation in `appimage_manager/i18n.py`.
  A test fails if one is missing. To add another language, extend that dictionary and `settings.LANGUAGES`.
- **Never run code from an AppImage** except where the user agreed (the DwarFS button). **Never delete anything**
  that this app did not create, unless the user edited or uninstalled that entry.
- Existing installations keep working: the markers `X-AppImageInstaller-*` and the folder names
  `appimage-installer` are intentionally unchanged.
- Check before you open a pull request: `python3 -m pytest`,
  `desktop-file-validate data/*.desktop`, `appstreamcli validate --no-net data/*.metainfo.xml`.

By contributing you agree that your work is licensed under GPL-3.0-or-later.
