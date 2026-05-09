#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"
VENV_DIR="${VENV_DIR:-.venv}"
MODE="${1:-base}"

usage() {
  cat <<'EOF'
Usage:
  ./run_mac.sh             Install base dependencies and launch
  ./run_mac.sh --base      Same as default
  ./run_mac.sh --full      Install full dependencies and launch
  ./run_mac.sh --help      Show this help

Environment variables:
  PYTHON_BIN               Python executable to use (default: python3)
  VENV_DIR                 Virtual environment directory (default: .venv)
EOF
}

case "$MODE" in
  ""|base|--base)
    REQUIREMENTS_FILE="requirements-base.txt"
    ;;
  full|--full)
    REQUIREMENTS_FILE="requirements-full.txt"
    ;;
  -h|--help|help)
    usage
    exit 0
    ;;
  *)
    echo "Unknown option: $MODE" >&2
    usage >&2
    exit 1
    ;;
esac

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This launcher is intended for macOS." >&2
  exit 1
fi

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Python executable not found: $PYTHON_BIN" >&2
  echo "Install Python 3.8+ and try again." >&2
  exit 1
fi

if [[ ! -d "$VENV_DIR" ]]; then
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

"$VENV_DIR/bin/python" -m pip install --upgrade pip
"$VENV_DIR/bin/python" -m pip install -r "$REQUIREMENTS_FILE"

exec "$VENV_DIR/bin/python" main.py
