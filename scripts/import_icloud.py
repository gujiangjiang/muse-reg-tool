#!/usr/bin/env python3
"""Run the optional iCloud mailbox import integration from a source checkout."""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from muse_reg.integrations.icloud import main  # noqa: E402


if __name__ == "__main__":
    main()
