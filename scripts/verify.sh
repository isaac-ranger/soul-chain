#!/usr/bin/env bash
set -euo pipefail

# Soul Chain — Verification Cycle
# Runs a verification check against a peer.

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

run_cli() {
    "$PYTHON" "$LIB_DIR/cli.py" "$@"
}

usage() {
    echo "Usage: verify.sh --peer NAME [--agent-id ID] [--json]"
    echo ""
    echo "Options:"
    echo "  --peer       Peer name to verify against (required)"
    echo "  --agent-id   This agent's ID"
    echo "  --json       JSON output"
}

PEER=""
AGENT_ID=""
JSON_FLAG=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --peer) PEER="$2"; shift 2 ;;
        --agent-id) AGENT_ID="$2"; shift 2 ;;
        --json) JSON_FLAG="--json"; shift ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Unknown arg: $1"; exit 1 ;;
    esac
done

if [[ -z "$PEER" ]]; then
    echo "Error: --peer is required"
    usage
    exit 1
fi

ARGS=("verify" "--peer" "$PEER")
if [[ -n "$AGENT_ID" ]]; then
    ARGS+=("--agent-id" "$AGENT_ID")
fi
if [[ -n "$JSON_FLAG" ]]; then
    ARGS+=("$JSON_FLAG")
fi

run_cli "${ARGS[@]}"
