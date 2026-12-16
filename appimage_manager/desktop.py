# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Reading, writing and editing freedesktop ``.desktop`` files."""

from __future__ import annotations

import configparser
import re
from dataclasses import dataclass, field
from pathlib import Path

GROUP = "Desktop Entry"

# Keys written by us so that we can find and cleanly remove our own entries.
KEY_MANAGED = "X-AppImageInstaller-Managed"
KEY_PATH = "X-AppImageInstaller-Path"
KEY_ICON = "X-AppImageInstaller-Icon"


def parse(path: Path | str) -> dict[str, str]:
    """Return the ``[Desktop Entry]`` group as a plain dict (empty on error)."""
    cp = configparser.RawConfigParser(strict=False, interpolation=None, delimiters=("=",))
    cp.optionxform = str  # keep key case
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            cp.read_file(fh)
    except (OSError, configparser.Error):
        return {}
    if not cp.has_section(GROUP):
        return {}
    return {k: v.strip() for k, v in cp.items(GROUP)}


def unescape(value: str) -> str:
    out, i = [], 0
    table = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\", ";": ";"}
    while i < len(value):
        if value[i] == "\\" and i + 1 < len(value) and value[i + 1] in table:
            out.append(table[value[i + 1]])
            i += 2
        else:
            out.append(value[i])
            i += 1
    return "".join(out)


def escape(value: str) -> str:
    """Escape a value of type ``string`` (no newlines, backslashes doubled)."""
    value = re.sub(r"[\x00-\x1f\x7f]", " ", value)
    return value.replace("\\", "\\\\")


# --------------------------------------------------------------------------
# Exec= lines
# --------------------------------------------------------------------------

_FIELD_CODE = re.compile(r"%[A-Za-z]")  # a whole token like %U, %f, %i
_FILE_CODE = re.compile(r"%[fFuU]")
_SAFE_ARG = re.compile(r"[A-Za-z0-9_@+=:,./-]+")


def quote_exec_arg(arg: str, force: bool = True) -> str:
    """Quote one argument of an ``Exec=`` line as required by the spec.

    ``force=False`` leaves harmless arguments (``--no-sandbox``) unquoted.
    """
    if not force and _SAFE_ARG.fullmatch(arg):
        return arg
    arg = arg.replace("%", "%%")
    arg = re.sub(r'(["`$\\])', r"\\\1", arg)  # Exec-level quoting
    return '"' + arg + '"'


def split_exec(value: str) -> list[str]:
    """Split an (already unescaped) ``Exec`` value into arguments.

    Handles double quotes with ``\\"``, ``\\```, ``\\$`` and ``\\\\`` escapes.
    Hand-written files are often sloppy, so a backslash outside quotes is
    accepted as an escape too.
    """
    args: list[str] = []
    cur: list[str] = []
    quoted = have = False
    i = 0
    while i < len(value):
        c = value[i]
        if quoted:
            if c == "\\" and i + 1 < len(value) and value[i + 1] in '"`$\\':
                cur.append(value[i + 1])
                i += 1
            elif c == '"':
                quoted = False
            else:
                cur.append(c)
        elif c == '"':
            quoted = have = True
        elif c in " \t":
            if have or cur:
                args.append("".join(cur))
                cur, have = [], False
        elif c == "\\" and i + 1 < len(value):
            cur.append(value[i + 1])
            i += 1
        else:
            cur.append(c)
        i += 1
    if have or cur:
        args.append("".join(cur))
    return args


@dataclass
class ExecParts:
    """``Exec=`` split into the pieces we care about.

    ``[prefix…] program [options…] [file field code]`` – e.g.
    ``env FOO=1 /home/me/App.AppImage --no-sandbox %U``.
    """

    program: str
    prefix: list[str] = field(default_factory=list)
    options: list[str] = field(default_factory=list)
    field_code: str = ""  # one of %f %F %u %U, or ""

    @classmethod
    def parse(cls, value: str) -> "ExecParts | None":
        """Parse an *unescaped* Exec value; ``None`` if no AppImage is launched."""
        tokens = split_exec(value)
        for i, tok in enumerate(tokens):
            if tok.lower().endswith(".appimage") and tok.startswith("/"):
                break
        else:
            return None

        def plain(t: str) -> str:
            return t if _FIELD_CODE.fullmatch(t) else t.replace("%%", "%")

        parts = cls(program=plain(tokens[i]), prefix=[plain(t) for t in tokens[:i]])
        for tok in tokens[i + 1:]:
            if _FILE_CODE.fullmatch(tok) and not parts.field_code:
                parts.field_code = tok
            else:
                parts.options.append(plain(tok))
        return parts

    def to_exec(self) -> str:
        """Unescaped Exec value (run it through :func:`escape` before writing)."""
        out = [quote_exec_arg(t, force=False) for t in self.prefix]
        out.append(quote_exec_arg(self.program))
        out += [t if _FIELD_CODE.fullmatch(t) else quote_exec_arg(t, force=False) for t in self.options]
        if self.field_code:
            out.append(self.field_code)
        return " ".join(out)

    def options_text(self) -> str:
        """The options as one editable line (``--no-sandbox --foo "a b"``)."""
        return join_options(self.options)


def _quote_plain(arg: str) -> str:
    if _SAFE_ARG.fullmatch(arg) or _FIELD_CODE.fullmatch(arg):
        return arg
    return '"' + re.sub(r'(["\\])', r"\\\1", arg) + '"'


def join_options(options: list[str]) -> str:
    """Options as one editable line (``--no-sandbox --foo "a b"``)."""
    return " ".join(_quote_plain(t) for t in options)


def parse_options(text: str) -> list[str]:
    """Inverse of :meth:`ExecParts.options_text` (what the user typed)."""
    return split_exec(text.strip())


def exec_line(program: str, field_code: str = "") -> str:
    return escape(ExecParts(program=program, field_code=field_code).to_exec())


# --------------------------------------------------------------------------
# writing / editing whole files
# --------------------------------------------------------------------------

def render(entries: list[tuple[str, str]]) -> str:
    """Render ``(key, already-escaped value)`` pairs as a desktop file."""
    lines = [f"[{GROUP}]"] + [f"{k}={v}" for k, v in entries if v != ""]
    return "\n".join(lines) + "\n"


def update_text(text: str, changes: dict[str, str | None],
                drop_prefixes: tuple[str, ...] = ()) -> str:
    """Change keys inside ``[Desktop Entry]`` and leave everything else alone.

    ``changes`` maps key → new (already escaped) value; ``None`` removes the
    key. Keys that do not exist yet are appended to the end of the group.
    ``drop_prefixes`` removes every key starting with one of them
    (e.g. ``("Name[",)`` for the localized names). Comments, other groups such
    as ``[Desktop Action …]``, key order and unknown keys are preserved.
    """
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if l.strip() == f"[{GROUP}]"), None)
    if start is None:
        raise ValueError("no [Desktop Entry] group")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))

    seen: set[str] = set()
    out_group: list[str] = []
    for line in lines[start + 1:end]:
        key = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if key is None:
            out_group.append(line)
        elif drop_prefixes and key.startswith(drop_prefixes):
            continue
        elif key in changes:
            if key in seen or changes[key] is None:
                continue  # drop duplicates and removed keys
            seen.add(key)
            out_group.append(f"{key}={changes[key]}")
        else:
            out_group.append(line)

    additions = [f"{k}={v}" for k, v in changes.items() if v is not None and k not in seen]
    insert_at = len(out_group)
    while insert_at > 0 and not out_group[insert_at - 1].strip():
        insert_at -= 1  # keep blank separator lines after the group
    out_group[insert_at:insert_at] = additions

    result = lines[:start + 1] + out_group + lines[end:]
    return "\n".join(result) + "\n"


def retarget_actions(text: str, old_program: str, new_program: str) -> str:
    """After the AppImage moved or was renamed: fix ``Exec=`` lines of the *other* groups.

    Menu entries can have ``[Desktop Action ...]`` groups (right-click menu of the launcher
    icon) whose ``Exec`` names the same file; they would otherwise keep pointing at the old path.
    """
    out, in_main = [], False
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_main = stripped == f"[{GROUP}]"
        elif not in_main and line.startswith("Exec="):
            parts = ExecParts.parse(unescape(line[5:].strip()))
            if parts is not None and parts.program == old_program:
                parts.program = new_program
                line = "Exec=" + escape(parts.to_exec())
        out.append(line)
    return "\n".join(out)
