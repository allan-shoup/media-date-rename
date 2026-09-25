#!/usr/bin/env bash
set -euo pipefail

# Resolve the project root regardless of where the script is called from
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
    echo "Installing package and dev dependencies..."
    .venv/bin/pip install -e ".[dev]" --quiet
fi

source $SCRIPT_DIR/.venv/bin/activate
# echo ""
# echo "Done. Activate the venv with:"
# echo "  source $SCRIPT_DIR/.venv/bin/activate"
# echo ""
# echo "Or add this line to ~/.zshrc to keep it in your PATH permanently:"
# echo "  export PATH=\"$SCRIPT_DIR/.venv/bin:\$PATH\""
