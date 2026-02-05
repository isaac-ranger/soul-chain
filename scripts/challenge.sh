#!/usr/bin/env bash
set -euo pipefail

# Soul Chain — Issue Challenge
# Challenges a peer's soul_update. Triggers review period.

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

usage() {
    echo "Usage: challenge.sh --peer NAME --reason TEXT --agent-id ID [--json]"
}

PEER=""
REASON=""
AGENT_ID=""
JSON_FLAG=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --peer) PEER="$2"; shift 2 ;;
        --reason) REASON="$2"; shift 2 ;;
        --agent-id) AGENT_ID="$2"; shift 2 ;;
        --json) JSON_FLAG="--json"; shift ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Unknown arg: $1"; exit 1 ;;
    esac
done

if [[ -z "$PEER" || -z "$REASON" || -z "$AGENT_ID" ]]; then
    echo "Error: --peer, --reason, and --agent-id are required"
    usage
    exit 1
fi

ARGS=("challenge" "--peer" "$PEER" "--reason" "$REASON" "--agent-id" "$AGENT_ID")
if [[ -n "$JSON_FLAG" ]]; then ARGS+=("$JSON_FLAG"); fi

"$PYTHON" "$LIB_DIR/cli.py" "${ARGS[@]}"
