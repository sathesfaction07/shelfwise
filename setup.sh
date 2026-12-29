#!/usr/bin/env bash
# Installs Shelfwise into its own folder (.venv) and opens the sample shop. Free, no account.
set -euo pipefail
cd "$(dirname "$0")"

python=""
for name in python3 python; do
    if command -v "$name" >/dev/null && "$name" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
        python="$name"
        break
    fi
done
[ -n "$python" ] || { echo "Python 3.11 or newer is needed: https://www.python.org/downloads/"; exit 1; }

[ -d .venv ] || "$python" -m venv .venv
bin=.venv/bin
[ -d .venv/Scripts ] && bin=.venv/Scripts

"$bin/python" -m pip install --quiet -e .
exec "$bin/python" app.py
