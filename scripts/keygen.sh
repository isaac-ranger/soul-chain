#!/usr/bin/env bash
set -euo pipefail

# Soul Chain — Key Generation
# Generates an Ed25519 keypair for this agent.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="$(dirname "$SCRIPT_DIR")"
SOULCHAIN_HOME="${SOULCHAIN_HOME:-$HOME/enclave/soulchain}"

# Detect python binary
PYTHON=""
for cmd in python3 python; do
    if command -v "$cmd" &>/dev/null; then
        PYTHON="$cmd"
        break
    fi
done

if [[ -z "$PYTHON" ]]; then
    echo "Error: python3 or python not found in PATH"
    exit 1
fi

# Parse args
NAME="agent"
OUT=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --name) NAME="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        --help|-h)
            echo "Usage: keygen.sh [--name KEY_NAME] [--out DIR]"
            echo "  --name  Key name (default: agent)"
            echo "  --out   Output directory (default: \$SOULCHAIN_HOME/keys)"
            exit 0
            ;;
        *) echo "Unknown arg: $1"; exit 1 ;;
    esac
done

ARGS=("keygen" "--name" "$NAME")
if [[ -n "$OUT" ]]; then
    ARGS+=("--out" "$OUT")
fi

"$PYTHON" "$LIB_DIR/cli.py" "${ARGS[@]}"
