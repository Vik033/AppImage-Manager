# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Install and uninstall AppImages (copy file, menu entry, icon)."""

from __future__ import annotations

import errno
import os
import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal

from . import desktop, paths
from .appimage import AppImageInfo, NotAnAppImage, check_appimage, inspect as inspect_appimage, is_electron

IconMode = Literal["bundled", "custom", "none"]
EditIconMode = Literal["keep", "bundled", "custom", "none"]
Progress = Callable[[float], None]
GENERIC_ICON = "application-x-executable"
ID_PREFIX = "appimage-"
NO_SANDBOX = "--no-sandbox"


class InstallError(Exception):
    """Installation failed; the message is safe to show to the user."""


class AlreadyExists(InstallError):
    """The app (file or menu entry) is already installed; retry with ``overwrite``."""

    def __init__(self, path: Path):
        super().__init__(str(path))
        self.path = path


@dataclass
class InstallRequest:
    info: AppImageInfo
    name: str
    install_dir: Path
    icon_mode: IconMode = "bundled"
    custom_icon: Path | None = None
    move: bool = True  # delete the original after installing
    overwrite: bool = False
    options: str = ""  # launch options, e.g. "--no-sandbox"


@dataclass
class InstalledApp:
    """A menu entry that launches an AppImage.

    ``managed`` entries were written by this app. Others ("external") are
    hand-made or from other tools; they can be listed, edited (which adopts
    them) and uninstalled too.
    """

    desktop_file: Path
    name: str
    appimage_path: Path
    icon_path: Path | None = None  # our own copy in the icon store (safe to delete)
    icon_value: str = ""  # raw Icon= value: absolute path or theme icon name
    version: str = ""
    comment: str = ""
    managed: bool = True
    exec: desktop.ExecParts | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def exists(self) -> bool:
        return self.appimage_path.is_file()

    @property
    def size(self) -> int:
        try:
            return self.appimage_path.stat().st_size
        except OSError:
            return 0

    @property
    def icon_display(self) -> str:
        """What to show: an existing icon file path, else a theme icon name."""
        value = self.icon_value
        if value.startswith("/"):
            return value if os.path.isfile(value) else GENERIC_ICON
        return value or GENERIC_ICON


@dataclass
class UpdateRequest:
    app: InstalledApp
    name: str
    icon_mode: EditIconMode = "keep"
    custom_icon: Path | None = None
    bundled_icon: Path | None = None  # from AppImageInfo.icon_path
    options: str = ""  # launch options as typed by the user
    new_dir: Path | None = None  # move the AppImage here


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def slugify(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "app"


def safe_filename(name: str) -> str:
    name = re.sub(r"[\x00-\x1f\x7f/\\]", "_", name).strip().lstrip(".")
    if not name.lower().endswith(".appimage"):
        name += ".AppImage"
    return name


def icon_extension(path: Path) -> str | None:
    """Detect the icon type from its content (not from the file name)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(512)
    except OSError:
        return None
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head.lstrip().startswith(b"/* XPM */"):
        return ".xpm"
    if b"<svg" in head or (head.lstrip().startswith(b"<?xml") and path.suffix.lower() == ".svg"):
        return ".svg"
    return None


def sandbox_restricted(sysctl: str = "/proc/sys/kernel/apparmor_restrict_unprivileged_userns") -> bool:
    """Does this system block unprivileged user namespaces (Ubuntu 24.04+)?

    Chromium/Electron apps cannot start their sandbox there unless an AppArmor
    profile allows it - which a plain AppImage does not have.
    """
    try:
        return Path(sysctl).read_text().strip() == "1"
    except OSError:
        return False


def sandbox_problem(app: "InstalledApp") -> bool:
    """Will this entry most likely fail to start because of the blocked sandbox?

    True for Electron apps that are started without ``--no-sandbox`` on a
    system that restricts unprivileged user namespaces.
    """
    return bool(app.exec and app.exists and NO_SANDBOX not in app.exec.options
                and sandbox_restricted() and is_electron(app.appimage_path))


def _is_appimage_name(path: Path) -> bool:
    return path.name.lower().endswith(".appimage")


def refresh_desktop_database() -> None:
    tool = shutil.which("update-desktop-database")
    if tool:
        try:
            subprocess.run([tool, "-q", str(paths.applications_dir())],
                           stdin=subprocess.DEVNULL, timeout=20, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass


def _copy_with_progress(src: Path, dst: Path, progress: Progress | None) -> None:
    total = max(src.stat().st_size, 1)
    done = 0
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        while chunk := fin.read(1024 * 1024):
            fout.write(chunk)
            done += len(chunk)
            if progress:
                progress(min(done / total, 1.0))
    shutil.copymode(src, dst)


def _write_atomic(path: Path, text: str) -> None:
    """Write via temp file + rename; keeps the mode of an existing file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        shutil.copymode(path, tmp)
    except OSError:
        pass  # new file: default mode
    os.replace(tmp, path)


def _place_file(src: Path, dest: Path, move: bool, progress: Progress | None) -> list[str]:
    """Move (or copy) ``src`` to ``dest``; returns warnings. Raises ``OSError``."""
    warnings: list[str] = []
    moved = False
    if move:
        try:
            os.replace(src, dest)  # instant on the same filesystem
            moved = True
        except OSError as exc:
            if exc.errno != errno.EXDEV:
                raise
    if not moved:
        part = dest.with_name("." + dest.name + ".part")
        try:
            _copy_with_progress(src, part, progress)
            os.replace(part, dest)
        finally:
            part.unlink(missing_ok=True)
        if move:
            try:
                src.unlink()
            except OSError:
                warnings.append("The original file could not be removed.")
    return warnings


def _store_icon(icon_src: Path | None, desktop_id: str) -> Path | None:
    """Copy an icon into our store; ``None`` if there is none or it cannot be saved."""
    if not icon_src or not (ext := icon_extension(icon_src)):
        return None
    paths.icons_dir().mkdir(parents=True, exist_ok=True)
    target = paths.icons_dir() / f"{desktop_id}{ext}"
    shutil.copyfile(icon_src, target)
    return target


# --------------------------------------------------------------------------
# list
# --------------------------------------------------------------------------

def _load(desktop_file: Path) -> InstalledApp | None:
    """Read a menu entry; ``None`` if it does not launch an AppImage."""
    entry = desktop.parse(desktop_file)
    if not entry or entry.get("Type", "Application") != "Application":
        return None
    managed = entry.get(desktop.KEY_MANAGED) == "true"
    parts = desktop.ExecParts.parse(desktop.unescape(entry.get("Exec", "")))
    if managed and entry.get(desktop.KEY_PATH):
        path = Path(desktop.unescape(entry[desktop.KEY_PATH]))
    elif parts and not managed:
        path = Path(parts.program)
    else:
        return None
    own_icon = entry.get(desktop.KEY_ICON)
    return InstalledApp(
        desktop_file=desktop_file,
        name=desktop.unescape(entry.get("Name", desktop_file.stem)),
        appimage_path=path,
        icon_path=Path(desktop.unescape(own_icon)) if own_icon else None,
        icon_value=desktop.unescape(entry.get("Icon", "")),
        version=entry.get("X-AppImage-Version", ""),
        comment=desktop.unescape(entry.get("Comment", "")),
        managed=managed,
        exec=parts,
    )


def list_installed() -> list[InstalledApp]:
    """All menu entries that launch an AppImage (ours and external ones)."""
    apps_dir = paths.applications_dir()
    if not apps_dir.is_dir():
        return []
    apps = []
    for f in apps_dir.glob("*.desktop"):
        try:  # cheap pre-filter: most entries have nothing to do with AppImages
            if "appimage" not in f.read_text(encoding="utf-8", errors="replace").lower():
                continue
        except OSError:
            continue
        if app := _load(f):
            apps.append(app)
    return sorted(apps, key=lambda a: a.name.casefold())


def find_unintegrated(apps: list[InstalledApp]) -> list[Path]:
    """AppImages lying in our install folders that have no menu entry yet.

    Looks (non-recursively) into the default folder and every folder an
    existing entry already points to.
    """
    known = {os.path.realpath(a.appimage_path) for a in apps}
    dirs = {paths.default_install_dir(), *(a.appimage_path.parent for a in apps)}
    found: list[Path] = []
    for d in sorted(dirs):
        try:
            entries = sorted(d.iterdir())
        except OSError:
            continue
        for f in entries:
            if not (_is_appimage_name(f) and f.is_file()) or os.path.realpath(f) in known:
                continue
            try:
                with open(f, "rb") as fh:
                    if fh.read(4) != b"\x7fELF":
                        continue
            except OSError:
                continue
            found.append(f)
    return found


# --------------------------------------------------------------------------
# install
# --------------------------------------------------------------------------

def _pick_desktop_id(name: str, dest: Path, overwrite: bool) -> tuple[str, InstalledApp | None]:
    """Choose the menu entry id; returns it plus the entry it replaces (if any)."""
    base = ID_PREFIX + slugify(name)
    apps_dir = paths.applications_dir()
    for i in range(1, 100):
        cand = base if i == 1 else f"{base}-{i}"
        f = apps_dir / f"{cand}.desktop"
        if not f.exists():
            return cand, None
        existing = _load(f)
        if existing is None or not existing.managed:  # somebody else's file: never touch it
            continue
        if existing.appimage_path == dest or overwrite:
            return cand, existing
        raise AlreadyExists(existing.appimage_path)
    raise InstallError("Could not find a free menu entry name.")


def install(req: InstallRequest, progress: Progress | None = None) -> InstalledApp:
    src = req.info.path
    name = re.sub(r"\s+", " ", req.name).strip()
    if not name:
        raise InstallError("Please enter a name.")
    if not src.is_file():
        raise InstallError("The AppImage file no longer exists.")

    if req.icon_mode == "custom" and not (req.custom_icon and icon_extension(req.custom_icon)):
        raise InstallError("The chosen icon is not a valid PNG, SVG or XPM image.")

    dest_dir = req.install_dir.expanduser()
    dest = dest_dir / safe_filename(src.name)
    same_file = dest.exists() and os.path.samefile(src, dest)
    if dest.exists() and not same_file and not req.overwrite:
        raise AlreadyExists(dest)

    desktop_id, replaced = _pick_desktop_id(name, dest, req.overwrite)

    # --- 1. the AppImage itself -------------------------------------------
    warnings: list[str] = []
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        if not same_file:
            warnings += _place_file(src, dest, req.move, progress)
        dest.chmod(dest.stat().st_mode | 0o755)
    except OSError as exc:
        raise InstallError(exc.strerror or str(exc)) from exc

    # --- 2. icon ----------------------------------------------------------
    icon_value = GENERIC_ICON
    own_icon: Path | None = None
    icon_src = req.info.icon_path if req.icon_mode == "bundled" else \
        req.custom_icon if req.icon_mode == "custom" else None
    try:
        own_icon = _store_icon(icon_src, desktop_id)
    except OSError:
        warnings.append("The icon could not be saved.")
    if own_icon:
        icon_value = str(own_icon)

    # --- 3. menu entry ----------------------------------------------------
    info = req.info
    categories = info.categories if re.fullmatch(r"[A-Za-z0-9;._-]+", info.categories or "") else ""
    extra = dict(info.extra_desktop)
    if name != info.name:  # names from the image would contradict the user's choice
        extra = {k: v for k, v in extra.items() if not k.startswith(("Name[", "GenericName["))}

    exec_parts = desktop.ExecParts(program=str(dest), options=desktop.parse_options(req.options),
                                   field_code=info.field_code)
    entries: list[tuple[str, str]] = [
        ("Type", "Application"),
        ("Version", "1.0"),
        ("Name", desktop.escape(name)),
        *sorted(extra.items()),
        ("Comment", desktop.escape(info.comment)),
        ("Exec", desktop.escape(exec_parts.to_exec())),
        ("Icon", desktop.escape(icon_value)),
        ("Terminal", "false"),
        ("Categories", categories or "Utility;"),
        ("StartupWMClass", desktop.escape(info.startup_wm_class)),
        ("MimeType", info.mime_types if re.fullmatch(r"[A-Za-z0-9;/.+_-]*", info.mime_types) else ""),
        ("X-AppImage-Version", desktop.escape(info.version)),
        (desktop.KEY_MANAGED, "true"),
        (desktop.KEY_PATH, desktop.escape(str(dest))),
        (desktop.KEY_ICON, desktop.escape(str(own_icon)) if own_icon else ""),
    ]
    desktop_file = paths.applications_dir() / f"{desktop_id}.desktop"
    try:
        _write_atomic(desktop_file, desktop.render(entries))
    except OSError as exc:
        raise InstallError(exc.strerror or str(exc)) from exc

    # Replacing an older install under a different file name: drop its leftovers.
    if replaced is not None:
        if replaced.appimage_path != dest:
            _remove_appimage(replaced.appimage_path)
        if replaced.icon_path and replaced.icon_path != own_icon:
            _remove_icon(replaced.icon_path)

    refresh_desktop_database()
    return InstalledApp(
        desktop_file=desktop_file, name=name, appimage_path=dest, icon_path=own_icon,
        icon_value=icon_value, version=info.version, comment=info.comment,
        exec=exec_parts, warnings=warnings)


# --------------------------------------------------------------------------
# uninstall
# --------------------------------------------------------------------------

def _remove_appimage(path: Path) -> bool:
    """Delete an AppImage, but only if it really looks like one (never follow links)."""
    if path.is_absolute() and _is_appimage_name(path) and path.is_file() and not path.is_symlink():
        path.unlink()
        return True
    return False


def _remove_icon(path: Path) -> None:
    try:  # only touch icons inside our own store
        if path.resolve().parent == paths.icons_dir().resolve() and not path.is_symlink():
            path.unlink(missing_ok=True)
    except OSError:
        pass


def uninstall(app: InstalledApp) -> None:
    try:
        _remove_appimage(app.appimage_path)
        if app.icon_path:
            _remove_icon(app.icon_path)
        app.desktop_file.unlink(missing_ok=True)
    except OSError as exc:
        raise InstallError(exc.strerror or str(exc)) from exc
    refresh_desktop_database()


# --------------------------------------------------------------------------
# update (edit an installed or external entry)
# --------------------------------------------------------------------------

def update(req: UpdateRequest, progress: Progress | None = None) -> InstalledApp:
    """Change name, icon, launch options and/or location of an entry.

    Only the keys that actually change are rewritten, everything else in the
    ``.desktop`` file (comments, actions, unknown keys, file mode) is kept.
    Editing an external entry adopts it (adds our marker keys).
    """
    app = req.app
    name = re.sub(r"\s+", " ", req.name).strip()
    if not name:
        raise InstallError("Please enter a name.")
    if app.exec is None:
        raise InstallError("This menu entry cannot be edited.")
    if req.icon_mode == "custom" and not (req.custom_icon and icon_extension(req.custom_icon)):
        raise InstallError("The chosen icon is not a valid PNG, SVG or XPM image.")
    if req.icon_mode == "bundled" and not (req.bundled_icon and icon_extension(req.bundled_icon)):
        raise InstallError("The chosen icon is not a valid PNG, SVG or XPM image.")

    src = app.appimage_path
    dest = src
    if req.new_dir and req.new_dir.expanduser() != src.parent:
        if not src.is_file():
            raise InstallError("The AppImage file no longer exists.")
        dest = req.new_dir.expanduser() / src.name
        if dest.exists():
            raise InstallError("A file with this name already exists in that folder.")

    try:
        text = app.desktop_file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise InstallError(exc.strerror or str(exc)) from exc

    desktop_id = app.desktop_file.stem
    warnings: list[str] = []

    # --- icon (copy first: harmless if a later step fails) -------------------
    changes: dict[str, str | None] = {}
    own_icon = app.icon_path
    if req.icon_mode != "keep":
        icon_src = req.bundled_icon if req.icon_mode == "bundled" else \
            req.custom_icon if req.icon_mode == "custom" else None
        new_icon, failed = None, False
        if icon_src:
            try:
                new_icon = _store_icon(icon_src, desktop_id)
            except OSError:
                failed = True
                warnings.append("The icon could not be saved.")
        if not failed:  # on failure the old icon simply stays
            own_icon = new_icon
            changes["Icon"] = desktop.escape(str(new_icon)) if new_icon else GENERIC_ICON

    # --- the AppImage file ------------------------------------------------------
    moved = dest != src
    if moved:
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            warnings += _place_file(src, dest, True, progress)
        except OSError as exc:
            raise InstallError(exc.strerror or str(exc)) from exc

    # --- the menu entry -------------------------------------------------------------
    parts = desktop.ExecParts(program=str(dest), prefix=list(app.exec.prefix),
                              options=desktop.parse_options(req.options),
                              field_code=app.exec.field_code)
    if moved or parts.options != app.exec.options:
        changes["Exec"] = desktop.escape(parts.to_exec())
    if name != app.name:
        changes["Name"] = desktop.escape(name)
    changes[desktop.KEY_MANAGED] = "true"
    changes[desktop.KEY_PATH] = desktop.escape(str(dest))
    changes[desktop.KEY_ICON] = desktop.escape(str(own_icon)) if own_icon else None
    try:
        new_text = desktop.update_text(
            text, changes, drop_prefixes=("Name[", "GenericName[") if name != app.name else ())
        if moved:
            new_text = desktop.retarget_actions(new_text, str(src), str(dest))
        _write_atomic(app.desktop_file, new_text)
    except (OSError, ValueError) as exc:
        if moved:  # undo the move so that file and menu entry stay in sync
            try:
                os.replace(dest, src)
            except OSError:
                pass
        raise InstallError(getattr(exc, "strerror", None) or "This menu entry cannot be edited.") from exc

    if app.icon_path and app.icon_path != own_icon:  # replaced or removed our own icon
        _remove_icon(app.icon_path)
    refresh_desktop_database()
    updated = _load(app.desktop_file)
    if updated is None:
        raise InstallError("This menu entry cannot be edited.")
    updated.warnings = warnings
    return updated


def enable_no_sandbox(app: InstalledApp) -> InstalledApp:
    """Add ``--no-sandbox`` to the launch options of an entry."""
    if app.exec is None:
        raise InstallError("This menu entry cannot be edited.")
    options = list(app.exec.options)
    if NO_SANDBOX not in options:
        options.append(NO_SANDBOX)
    return update(UpdateRequest(app=app, name=app.name, options=desktop.join_options(options)))


# --------------------------------------------------------------------------
# replace the file with a newer version (update)
# --------------------------------------------------------------------------

def replace_appimage(app: InstalledApp, new_file: Path, filename: str) -> InstalledApp:
    """Swap the installed AppImage for ``new_file`` and keep everything else.

    Name, icon, launch options and the rest of the menu entry stay as they are;
    only the path (and the version, if the new file tells it) change. If the new
    file has another name the old file is removed afterwards. ``new_file`` should
    lie in the same folder so that the swap is atomic. On any failure the old
    version is restored and the new file is left for the caller to delete.
    """
    if app.exec is None:
        raise InstallError("This menu entry cannot be edited.")
    try:
        check_appimage(new_file)
    except NotAnAppImage as exc:
        raise InstallError("The downloaded file is not a valid AppImage.") from exc

    old = app.appimage_path
    dest = old.parent / safe_filename(filename)
    if dest != old and dest.exists():
        raise InstallError("A file with this name already exists in that folder.")
    try:
        text = app.desktop_file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise InstallError(exc.strerror or str(exc)) from exc

    backup = old.with_name("." + old.name + ".bak") if dest == old else None
    try:
        new_file.chmod(new_file.stat().st_mode | 0o755)
        if backup is not None:  # keep the running/old version until everything worked
            os.replace(old, backup)
        os.replace(new_file, dest)
        version = ""
        try:  # a newer file usually knows its own version
            info = inspect_appimage(dest)
            version, _ = info.version, info.cleanup()
        except (NotAnAppImage, OSError):
            pass
        parts = desktop.ExecParts(program=str(dest), prefix=list(app.exec.prefix),
                                  options=list(app.exec.options), field_code=app.exec.field_code)
        changes: dict[str, str | None] = {
            "Exec": desktop.escape(parts.to_exec()),
            desktop.KEY_MANAGED: "true",
            desktop.KEY_PATH: desktop.escape(str(dest)),
        }
        if version:
            changes["X-AppImage-Version"] = desktop.escape(version)
        new_text = desktop.update_text(text, changes)
        if dest != old:
            new_text = desktop.retarget_actions(new_text, str(old), str(dest))
        _write_atomic(app.desktop_file, new_text)
    except (OSError, ValueError) as exc:
        try:  # undo: bring the old version back
            if backup is not None and backup.exists():
                os.replace(backup, dest)
            elif dest != old:
                dest.unlink(missing_ok=True)
        except OSError:
            pass
        raise InstallError(getattr(exc, "strerror", None) or "This menu entry cannot be edited.") from exc

    if backup is not None:
        backup.unlink(missing_ok=True)
    else:
        _remove_appimage(old)
    refresh_desktop_database()
    updated = _load(app.desktop_file)
    if updated is None:
        raise InstallError("This menu entry cannot be edited.")
    return updated
