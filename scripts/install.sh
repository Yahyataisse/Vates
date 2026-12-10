#!/usr/bin/env bash
set -euo pipefail

echo "✦ Installing Vates (Vox Localis, Ratio Libera)..."

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: Python 3.10+ is required." >&2
  exit 1
fi

if command -v pipx >/dev/null 2>&1; then
  pipx install "git+https://github.com/yahyataisse/vates.git#egg=vates[llamacpp]"
else
  python3 -m pip install --user "git+https://github.com/yahyataisse/vates.git#egg=vates[llamacpp]"
fi

echo ""
echo "✓ Vates installed! Run 'vates doctor' to verify your hardware or 'vates' to start the Web UI."
