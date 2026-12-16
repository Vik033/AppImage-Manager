#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
# Runs the tests for GitHub Actions. If they fail, the end of the output is also published as an
# annotation ("::error"), which can be read on the run's page and through the public API without logging in.
set -uo pipefail
cd "$(dirname "$0")/.."

{
  echo "python:       $(python3 --version 2>&1)"
  echo "pytest:       $(python3 -m pytest --version 2>&1 | head -1)"
  echo "unsquashfs:   $(unsquashfs -version 2>&1 | head -1)"
  echo "gcc:          $(gcc --version 2>&1 | head -1)"
  python3 - <<'PY' 2>&1
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw
print(f"gtk / adw:    {Gtk.get_major_version()}.{Gtk.get_minor_version()} / {Adw.MAJOR_VERSION}.{Adw.MINOR_VERSION}")
PY
} | tee ci-environment.log

python3 -m pytest -q --tb=short -rfE "$@" 2>&1 | tee pytest.log
status=${PIPESTATUS[0]}

if [ "$status" -ne 0 ]; then
  python3 - <<'PY'
import pathlib
text = "\n".join(pathlib.Path("ci-environment.log").read_text().splitlines()
                 + [""] + pathlib.Path("pytest.log").read_text().splitlines()[-70:])
escaped = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
print(f"::error title=Tests failed::{escaped}")
PY
fi
exit "$status"
