# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Managing existing entries: external detection, editing, moving, adopting."""

import ast
import os
from pathlib import Path

import pytest

from appimage_manager import desktop, installer, paths
from appimage_manager.desktop import ExecParts
from conftest import make_png

ROOT = Path(__file__).resolve().parent.parent


# ---- helpers ----------------------------------------------------------------

def fake_appimage(path: Path, size=2048) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x7fELF" + b"\0" * size)
    path.chmod(0o755)
    return path


def write_entry(name: str, text: str, mode=0o644) -> Path:
    f = paths.applications_dir() / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    f.chmod(mode)
    return f


def external(tmp_path, exec_tpl="{p} --no-sandbox", icon=True, name="saber.desktop"):
    """A hand-written menu entry like the ones people create themselves."""
    img = fake_appimage(tmp_path / "Apps" / "Saber.AppImage")
    icon_file = tmp_path / "foreign" / "saber.png"
    icon_file.parent.mkdir(exist_ok=True)
    icon_file.write_bytes(make_png())
    f = write_entry(name, f"""# my own comment
[Desktop Entry]
Type=Application
Name=Saber
Name[de]=Säbel
Comment=Notes
Exec={exec_tpl.format(p=img)}
Icon={icon_file if icon else 'saber'}
X-Custom=keep me

[Desktop Action new]
Name=New note
Exec={img} --new
""", mode=0o755)
    return f, img, icon_file


def only_app():
    (app,) = installer.list_installed()
    return app


def req(app, **kw):
    kw.setdefault("name", app.name)
    kw.setdefault("options", app.exec.options_text() if app.exec else "")
    return installer.UpdateRequest(app=app, **kw)


# ---- Exec parsing ---------------------------------------------------------------

@pytest.mark.parametrize("value,prefix,program,options,code", [
    ('/a/App.AppImage', [], "/a/App.AppImage", [], ""),
    ('/a/App.AppImage --no-sandbox', [], "/a/App.AppImage", ["--no-sandbox"], ""),
    ('"/a/My App.AppImage" %U', [], "/a/My App.AppImage", [], "%U"),
    ('env FOO=1 /a/App.AppImage --x "a b" %F', ["env", "FOO=1"], "/a/App.AppImage", ["--x", "a b"], "%F"),
    ('/a/App.appimage %u --y', [], "/a/App.appimage", ["--y"], "%u"),
    ('"/a/100%% app.AppImage"', [], "/a/100% app.AppImage", [], ""),
    ('/a/App.AppImage %i', [], "/a/App.AppImage", ["%i"], ""),
])
def test_exec_parts_parse(value, prefix, program, options, code):
    p = ExecParts.parse(value)
    assert (p.prefix, p.program, p.options, p.field_code) == (prefix, program, options, code)


@pytest.mark.parametrize("value", ["firefox %u", "sh -c 'x'", "app.AppImage", ""])
def test_exec_parts_rejects_non_appimage_or_relative(value):
    assert ExecParts.parse(value) is None


def test_exec_parts_roundtrip_is_stable():
    for value in ['env A=1 "/a/My App.AppImage" --no-sandbox --title "x y" %U', '/a/b.AppImage']:
        p = ExecParts.parse(value)
        again = ExecParts.parse(p.to_exec())
        assert again == p
        assert desktop.parse_options(p.options_text()) == p.options


def test_split_exec_escapes():
    assert desktop.split_exec(r'"a \"b\" \$c \\ d" e\ f') == ['a "b" $c \\ d', "e f"]


# ---- update_text ---------------------------------------------------------------

def test_update_text_changes_only_what_is_asked():
    text = "# c\n[Desktop Entry]\nName=A\nName[de]=B\nExec=x\nFoo=1\n\n[Desktop Action n]\nName=N\n"
    out = desktop.update_text(text, {"Name": "Z", "New": "1", "Foo": None}, drop_prefixes=("Name[",))
    assert out == "# c\n[Desktop Entry]\nName=Z\nExec=x\nNew=1\n\n[Desktop Action n]\nName=N\n"


def test_update_text_dedupes_and_requires_group():
    out = desktop.update_text("[Desktop Entry]\nIcon=a\nIcon=b\n", {"Icon": "c"})
    assert out.count("Icon=") == 1 and "Icon=c" in out
    with pytest.raises(ValueError):
        desktop.update_text("[Other]\nA=1\n", {"A": "2"})


# ---- detecting external entries ---------------------------------------------------

def test_list_finds_external_entries_and_ignores_the_rest(tmp_path):
    f, img, icon = external(tmp_path)
    write_entry("firefox.desktop", "[Desktop Entry]\nType=Application\nName=Fx\nExec=firefox %u\n")
    write_entry("rel.desktop", "[Desktop Entry]\nType=Application\nName=Rel\nExec=Rel.AppImage\n")
    write_entry("mention.desktop", "[Desktop Entry]\nType=Application\nName=Mentions AppImage\nExec=true\n")
    write_entry("link.desktop", "[Desktop Entry]\nType=Link\nName=L\nExec=/x/L.AppImage\n")
    app = only_app()
    assert not app.managed
    assert (app.name, app.appimage_path, app.icon_value) == ("Saber", img, str(icon))
    assert app.exec.options == ["--no-sandbox"] and app.icon_path is None
    assert app.icon_display == str(icon)


def test_icon_display_falls_back_for_missing_file_and_theme_names(tmp_path):
    f, img, icon = external(tmp_path, icon=False)
    assert only_app().icon_display == "saber"  # theme icon name
    icon_path = tmp_path / "gone.png"
    f.write_text(f.read_text().replace("Icon=saber", f"Icon={icon_path}"))
    assert only_app().icon_display == installer.GENERIC_ICON


# ---- editing -----------------------------------------------------------------------

def test_rename_external_touches_only_name_and_adopts(tmp_path):
    f, img, icon = external(tmp_path)
    before = f.read_text()
    exec_before = [l for l in before.splitlines() if l.startswith("Exec=")][0]
    new = installer.update(req(only_app(), name="Saber Notes"))
    after = f.read_text()
    assert new.managed and new.name == "Saber Notes" and new.appimage_path == img
    assert exec_before in after.splitlines()          # Exec line byte-identical
    assert "Name[de]" not in after                      # stale translation dropped
    assert "# my own comment" in after and "X-Custom=keep me" in after
    assert "[Desktop Action new]" in after and f"Exec={img} --new" in after
    assert (f.stat().st_mode & 0o777) == 0o755          # file mode kept
    assert icon.exists()


def test_keep_everything_if_nothing_changed_still_valid(tmp_path):
    f, img, icon = external(tmp_path)
    installer.update(req(only_app()))
    app = only_app()
    assert app.managed and app.exec.options == ["--no-sandbox"] and app.icon_value == str(icon)


def test_change_icon_custom_leaves_foreign_icon_alone(tmp_path):
    f, img, icon = external(tmp_path)
    mine = tmp_path / "mine.png"
    mine.write_bytes(make_png(32))
    new = installer.update(req(only_app(), icon_mode="custom", custom_icon=mine))
    assert new.icon_path.parent == paths.icons_dir() and new.icon_path.read_bytes() == make_png(32)
    assert new.icon_value == str(new.icon_path)
    assert icon.exists()  # not ours → never deleted


def test_change_icon_replaces_own_icon_and_none_removes_it(tmp_path):
    f, img, icon = external(tmp_path)
    svg = tmp_path / "i.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    png = tmp_path / "i.png"
    png.write_bytes(make_png())
    a = installer.update(req(only_app(), icon_mode="custom", custom_icon=png))
    old = a.icon_path
    b = installer.update(req(a, icon_mode="custom", custom_icon=svg))
    assert b.icon_path.suffix == ".svg" and not old.exists()
    c = installer.update(req(b, icon_mode="none"))
    assert c.icon_path is None and c.icon_value == installer.GENERIC_ICON
    assert list(paths.icons_dir().iterdir()) == []


def test_bundled_icon_mode(tmp_path):
    f, img, icon = external(tmp_path)
    app = installer.update(req(only_app(), icon_mode="bundled", bundled_icon=icon))
    assert app.icon_path.read_bytes() == make_png()
    with pytest.raises(installer.InstallError):
        installer.update(req(app, icon_mode="bundled", bundled_icon=None))


def test_bad_icon_rejected_before_any_change(tmp_path):
    f, img, icon = external(tmp_path)
    before = f.read_text()
    bad = tmp_path / "bad.png"
    bad.write_text("nope")
    with pytest.raises(installer.InstallError):
        installer.update(req(only_app(), icon_mode="custom", custom_icon=bad, name="Changed"))
    assert f.read_text() == before


def test_edit_launch_options_keeps_prefix_and_field_code(tmp_path):
    f, img, icon = external(tmp_path, exec_tpl='env FOO=1 "{p}" --no-sandbox %U')
    app = only_app()
    assert app.exec.prefix == ["env", "FOO=1"] and app.exec.field_code == "%U"
    installer.update(req(app, options='--ozone-platform=wayland --title "a b"'))
    again = only_app()
    assert again.exec.prefix == ["env", "FOO=1"] and again.exec.field_code == "%U"
    assert again.exec.options == ["--ozone-platform=wayland", "--title", "a b"]
    installer.update(req(again, options=""))
    assert only_app().exec.options == []


def test_move_location(tmp_path):
    f, img, icon = external(tmp_path, exec_tpl='env FOO=1 "{p}" --no-sandbox %U')
    target = tmp_path / "NewHome"
    new = installer.update(req(only_app(), new_dir=target))
    assert new.appimage_path == target / "Saber.AppImage"
    assert new.appimage_path.is_file() and not img.exists()
    assert new.exec.program == str(new.appimage_path)
    assert new.exec.prefix == ["env", "FOO=1"] and new.exec.options == ["--no-sandbox"]
    assert "Exec=" in f.read_text() and f"{img}" not in [l for l in f.read_text().splitlines() if l.startswith("Exec=")][0]
    assert only_app().appimage_path == target / "Saber.AppImage"


def test_move_to_existing_name_is_refused_and_changes_nothing(tmp_path):
    f, img, icon = external(tmp_path)
    target = tmp_path / "Other"
    fake_appimage(target / "Saber.AppImage")
    before = f.read_text()
    with pytest.raises(installer.InstallError):
        installer.update(req(only_app(), new_dir=target, name="Renamed"))
    assert img.exists() and f.read_text() == before


def test_move_rolled_back_when_entry_cannot_be_written(tmp_path, monkeypatch):
    f, img, icon = external(tmp_path)
    target = tmp_path / "Elsewhere"

    def boom(*a, **k):
        raise OSError(13, "Permission denied")
    monkeypatch.setattr(installer, "_write_atomic", boom)
    with pytest.raises(installer.InstallError):
        installer.update(req(only_app(), new_dir=target))
    assert img.exists() and not (target / "Saber.AppImage").exists()


def test_edit_entry_whose_file_is_missing(tmp_path):
    f, img, icon = external(tmp_path)
    img.unlink()
    app = only_app()
    assert not app.exists
    installer.update(req(app, name="Still editable"))
    assert only_app().name == "Still editable"
    with pytest.raises(installer.InstallError):
        installer.update(req(only_app(), new_dir=tmp_path / "x"))


def test_edit_managed_entry_from_install(appimage, tmp_path):
    from appimage_manager import appimage as ai
    info = ai.inspect(appimage)
    app = installer.install(installer.InstallRequest(info=info, name="Test App",
                                                     install_dir=tmp_path / "Apps"))
    updated = installer.update(req(app, name="Renamed", new_dir=tmp_path / "Moved", options="--foo"))
    assert updated.appimage_path.parent == tmp_path / "Moved" and updated.name == "Renamed"
    assert updated.exec.options == ["--foo"] and updated.exec.field_code == "%U"
    assert os.access(updated.appimage_path, os.X_OK)
    import subprocess
    assert subprocess.run(["desktop-file-validate", str(updated.desktop_file)]).returncode == 0
    info.cleanup()


# ---- uninstall / unintegrated -----------------------------------------------------------

def test_uninstall_external_removes_file_and_entry_but_not_foreign_icon(tmp_path):
    f, img, icon = external(tmp_path)
    installer.uninstall(only_app())
    assert not img.exists() and not f.exists() and icon.exists()


def test_find_unintegrated(tmp_path, monkeypatch):
    home = paths.real_home()
    monkeypatch.setattr(paths, "default_install_dir", lambda: home / "Applications")
    known = fake_appimage(home / "Applications" / "Known.AppImage")
    loose = fake_appimage(home / "Applications" / "Loose.AppImage")
    (home / "Applications" / "notes.txt").write_text("x")
    (home / "Applications" / "Fake.AppImage").write_text("not elf")
    other = fake_appimage(tmp_path / "Elsewhere" / "Other.AppImage")
    fake_appimage(tmp_path / "Elsewhere" / "Sibling.AppImage")
    write_entry("known.desktop", f"[Desktop Entry]\nType=Application\nName=K\nExec={known}\n")
    write_entry("other.desktop", f"[Desktop Entry]\nType=Application\nName=O\nExec={other}\n")
    found = installer.find_unintegrated(installer.list_installed())
    assert sorted(p.name for p in found) == ["Loose.AppImage", "Sibling.AppImage"]


# ---- electron / --no-sandbox -----------------------------------------------------------

def test_electron_detection(tmp_path):
    from appimage_manager import appimage as ai
    plain = ai.inspect(conftest_build(tmp_path / "Plain.AppImage"))
    elec = ai.inspect(conftest_build(tmp_path / "Elec.AppImage", electron=True))
    assert plain.is_electron is False and elec.is_electron is True
    plain.cleanup(); elec.cleanup()


def conftest_build(path, **kw):
    from conftest import build_appimage
    return build_appimage(path, **kw)


def test_install_with_no_sandbox_option(tmp_path):
    from appimage_manager import appimage as ai
    info = ai.inspect(conftest_build(tmp_path / "Elec.AppImage", electron=True))
    app = installer.install(installer.InstallRequest(
        info=info, name="Elec", install_dir=tmp_path / "Apps", options=installer.NO_SANDBOX))
    line = [l for l in app.desktop_file.read_text().splitlines() if l.startswith("Exec=")][0]
    assert line == f'Exec="{app.appimage_path}" --no-sandbox %U'
    assert only_app().exec.options == ["--no-sandbox"]
    # editing something else must keep the option
    installer.update(req(only_app(), name="Elec 2"))
    assert only_app().exec.options == ["--no-sandbox"]
    info.cleanup()


def test_install_without_options_has_plain_exec(appimage, tmp_path):
    from appimage_manager import appimage as ai
    info = ai.inspect(appimage)
    app = installer.install(installer.InstallRequest(info=info, name="T", install_dir=tmp_path / "Apps"))
    assert app.exec.options == [] and f'" %U' in app.desktop_file.read_text()
    info.cleanup()


def test_sandbox_restricted_reads_sysctl(tmp_path):
    f = tmp_path / "sysctl"
    assert installer.sandbox_restricted(str(f)) is False  # missing file
    f.write_text("0\n")
    assert installer.sandbox_restricted(str(f)) is False
    f.write_text("1\n")
    assert installer.sandbox_restricted(str(f)) is True


def test_join_options_roundtrip():
    opts = ["--no-sandbox", "--title", "a b", 'say "hi"']
    assert desktop.parse_options(desktop.join_options(opts)) == opts


# ---- [Desktop Action] lines follow a moved file ------------------------------------------------

def test_retarget_actions_only_touches_other_groups_and_matching_programs():
    text = ("[Desktop Entry]\nExec=/a/App.AppImage\n\n[Desktop Action new]\nExec=\"/a/App.AppImage\" --new %U\n"
            "[Desktop Action other]\nExec=/usr/bin/true\n[Desktop Action third]\nExec=env X=1 /a/App.AppImage --x\n")
    out = desktop.retarget_actions(text, "/a/App.AppImage", "/b/App 2.AppImage")
    assert "[Desktop Entry]\nExec=/a/App.AppImage\n" in out                    # main group is not this function's job
    assert 'Exec="/b/App 2.AppImage" --new %U' in out
    assert "Exec=/usr/bin/true" in out
    assert 'Exec=env X=1 "/b/App 2.AppImage" --x' in out
    assert out.count("/a/App.AppImage") == 1


def test_moving_an_entry_also_fixes_its_actions(tmp_path):
    f, img, icon = external(tmp_path)
    new = installer.update(req(only_app(), new_dir=tmp_path / "Elsewhere"))
    text = f.read_text()
    assert str(img) not in text and f'Exec="{new.appimage_path}" --new' in text


# ---- sandbox problem detection ---------------------------------------------------------------

def test_is_electron_on_non_appimage_and_missing(tmp_path):
    from appimage_manager import appimage as ai
    (tmp_path / "x.AppImage").write_text("hello")
    assert ai.is_electron(tmp_path / "x.AppImage") is False
    assert ai.is_electron(tmp_path / "missing.AppImage") is False


def test_is_electron_real_layout_and_cache(tmp_path, monkeypatch):
    from appimage_manager import appimage as ai
    elec = conftest_build(tmp_path / "Elec.AppImage", electron=True)
    assert ai.is_electron(elec) is True
    calls = []
    monkeypatch.setattr(ai._SquashRoot, "contains_basename", lambda *a, **k: calls.append(1) or False)
    assert ai.is_electron(elec) is True and not calls  # served from cache


@pytest.mark.parametrize("restricted,electron,options,expected", [
    (True, True, "", True),
    (True, True, "--no-sandbox", False),   # already fixed
    (False, True, "", False),              # system does not block the sandbox
    (True, False, "", False),              # not an Electron app
])
def test_sandbox_problem(tmp_path, monkeypatch, restricted, electron, options, expected):
    f, img, icon = external(tmp_path, exec_tpl="{p} " + options)
    monkeypatch.setattr(installer, "sandbox_restricted", lambda *a: restricted)
    monkeypatch.setattr(installer, "is_electron", lambda p: electron)
    assert installer.sandbox_problem(only_app()) is expected


def test_sandbox_problem_false_when_file_missing(tmp_path, monkeypatch):
    f, img, icon = external(tmp_path)
    img.unlink()
    monkeypatch.setattr(installer, "sandbox_restricted", lambda *a: True)
    monkeypatch.setattr(installer, "is_electron", lambda p: True)
    assert installer.sandbox_problem(only_app()) is False


def test_enable_no_sandbox_keeps_everything_else(tmp_path):
    f, img, icon = external(tmp_path, exec_tpl='env FOO=1 "{p}" --foo %U')
    app = installer.enable_no_sandbox(only_app())
    assert app.exec.prefix == ["env", "FOO=1"] and app.exec.field_code == "%U"
    assert app.exec.options == ["--foo", "--no-sandbox"]
    assert installer.enable_no_sandbox(app).exec.options == ["--foo", "--no-sandbox"]  # idempotent


# ---- translations ----------------------------------------------------------------------------

def _user_strings():
    """Every string literal the user can see: _("…"), InstallError("…"), warnings.append("…")."""
    found = set()
    for src in sorted((ROOT / "appimage_manager").glob("*.py")):
        if src.name == "i18n.py":
            continue
        tree = ast.parse(src.read_text())
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                continue
            f = node.func
            if (isinstance(f, ast.Name) and f.id in ("_", "InstallError", "UpdateError")) or \
               (isinstance(f, ast.Attribute) and f.attr == "append"
                    and isinstance(f.value, ast.Name) and f.value.id == "warnings"):
                found.add(node.args[0].value)
    return found


def test_every_user_visible_string_has_a_german_translation():
    from appimage_manager.i18n import DE
    missing = sorted(s for s in _user_strings() if s not in DE)
    assert not missing, f"add to i18n.DE: {missing}"
