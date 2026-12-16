#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
# Runs a command for GitHub Actions; if it fails, its output is also published as an annotation
# (readable without logging in).   usage: scripts/ci-run.sh "Title" command [arguments...]
set -uo pipefail
title="$1"
shift
output="$("$@" 2>&1)"
status=$?
printf '%s\n' "$output"
if [ "$status" -ne 0 ]; then
  CI_TITLE="$title" CI_OUTPUT="$output" python3 - <<'PY'
import os
text = "\n".join(os.environ["CI_OUTPUT"].splitlines()[-60:])
escaped = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
print(f"::error title={os.environ['CI_TITLE']} failed::{escaped}")
PY
fi
exit "$status"
