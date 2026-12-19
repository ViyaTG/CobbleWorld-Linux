"""Allow `python3 -m cobbleworld_linux` execution."""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
