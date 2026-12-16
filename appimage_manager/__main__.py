# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
import sys

from .ui import Application


def main() -> int:
    return Application().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
