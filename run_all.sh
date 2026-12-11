#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exec "${ANALYSIS_PYTHON:-python3}" -B src/17_reproduce.py "$@"
