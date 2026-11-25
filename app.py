#!/usr/bin/env python3
"""Animated Wallpaper: the single entry point.  No command opens the Settings app."""

from __future__ import annotations

import sys

from src.cli.main import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
