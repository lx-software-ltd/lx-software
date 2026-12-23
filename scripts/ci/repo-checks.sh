#!/usr/bin/env bash
set -euo pipefail
python3 scripts/check-contracts.py
python3 scripts/check-pillow-audit-ignore.py
