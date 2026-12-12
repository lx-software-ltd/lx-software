#!/usr/bin/env python3
"""Write the customer mail previews. This file is the capability probe."""

from __future__ import annotations

import os
import sys
from pathlib import Path

_ADMIN = Path(__file__).resolve().parents[2] / "backend" / "lambda" / "admin"
sys.path.insert(0, str(_ADMIN))

from mail_kit.preview import export  # noqa: E402
from mail_previews import previews  # noqa: E402


def main() -> None:
    out = os.environ.get("MAIL_PREVIEW_OUT", "").strip()
    if not out:
        raise SystemExit("MAIL_PREVIEW_OUT is missing.")
    export(previews(), Path(out), product="LX Software")


if __name__ == "__main__":
    main()
