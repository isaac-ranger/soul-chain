#!/usr/bin/env bash
set -euo pipefail

# Soul Chain — Status Display
# Shows chain health, peer status, and audit info.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="$(dirname "$SCRIPT_DIR")"
SOULCHAIN_HOME="${SOULCHAIN_HOME:-$HOME/enclave/soulchain}"

PYTHON=""
for cmd in python3 python; do
    if command -v "$cmd" &>/dev/null; then
        PYTHON="$cmd"
        break
    fi
done
if [[ -z "$PYTHON" ]]; then
    echo "Error: python3 or python not found"
    exit 1
fi

CHAIN_ARG=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --chain) CHAIN_ARG="--chain $2"; shift 2 ;;
        --help|-h) echo "Usage: status.sh [--chain PATH]"; exit 0 ;;
        *) echo "Unknown arg: $1"; exit 1 ;;
    esac
done

"$PYTHON" "$LIB_DIR/cli.py" status $CHAIN_ARG
