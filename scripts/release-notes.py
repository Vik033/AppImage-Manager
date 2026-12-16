#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Print the GitHub release notes for a version: the CHANGELOG section plus install help for beginners.

    python3 scripts/release-notes.py v0.1.0
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def changelog_section(version: str) -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(rf"^## {re.escape(version)}\b[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return match.group(1).strip() if match else ""


def notes(version: str) -> str:
    version = version.lstrip("v")
    changes = changelog_section(version)
    parts = [f"## What's new in {version}\n\n{changes}" if changes else f"## AppImage Manager {version}"]
    parts.append(f"""## Install (no terminal needed)

1. Download **`appimage-manager_{version}_all.deb`** from the files below.
2. Double-click it and click **Install** in your software center.
3. Press the **Super key** (Windows key), type *AppImage Manager* and start it.

Other Linux systems: see the [README](https://github.com/Vik033/AppImage-Manager#install-appimage-manager-no-terminal-needed).""")
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: release-notes.py <version>")
    sys.stdout.write(notes(sys.argv[1]))
