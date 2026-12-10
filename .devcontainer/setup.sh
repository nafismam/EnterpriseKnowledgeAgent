#!/usr/bin/env bash
# Install the same dependencies as the local chat.
set -euo pipefail

python -m pip install -r requirements-web.txt
if ! command -v ollama >/dev/null; then
    installer=$(mktemp)
    trap 'rm -f "$installer"' EXIT
    curl -fsSL https://ollama.com/install.sh -o "$installer"
    sh "$installer"
fi
