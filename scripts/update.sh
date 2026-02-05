#!/usr/bin/env bash
set -euo pipefail

# Soul Chain — SOUL Update Announcement
# Appends a new soul_update event to the chain after SOUL.md changes.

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
    echo "Usage: update.sh --soul-path PATH --agent-id ID --summary TEXT [options]"
    echo ""
    echo "Options:"
    echo "  --soul-path     Path to current SOUL.md (required)"
    echo "  --agent-id      This agent's ID (required)"
    echo "  --summary       Change summary (required)"
    echo "  --version       Soul version (semver)"
    echo "  --change-class  Change class: mutable|structural|fixed_star (default: mutable)"
    echo "  --prev-hash     Previous soul hash digest"
    echo "  --json          JSON output"
}

SOUL_PATH=""
AGENT_ID=""
SUMMARY=""
VERSION=""
CHANGE_CLASS="mutable"
PREV_HASH=""
JSON_FLAG=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --soul-path) SOUL_PATH="$2"; shift 2 ;;
        --agent-id) AGENT_ID="$2"; shift 2 ;;
        --summary) SUMMARY="$2"; shift 2 ;;
        --version) VERSION="$2"; shift 2 ;;
        --change-class) CHANGE_CLASS="$2"; shift 2 ;;
        --prev-hash) PREV_HASH="$2"; shift 2 ;;
        --json) JSON_FLAG="--json"; shift ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Unknown arg: $1"; exit 1 ;;
    esac
done

if [[ -z "$SOUL_PATH" || -z "$AGENT_ID" || -z "$SUMMARY" ]]; then
    echo "Error: --soul-path, --agent-id, and --summary are required"
    usage
    exit 1
fi

ARGS=(
    "append"
    "--soul-path" "$SOUL_PATH"
    "--agent-id" "$AGENT_ID"
    "--summary" "$SUMMARY"
    "--change-class" "$CHANGE_CLASS"
)

if [[ -n "$VERSION" ]]; then ARGS+=("--version" "$VERSION"); fi
if [[ -n "$PREV_HASH" ]]; then ARGS+=("--prev-hash" "$PREV_HASH"); fi
if [[ -n "$JSON_FLAG" ]]; then ARGS+=("$JSON_FLAG"); fi

run_cli "${ARGS[@]}"
