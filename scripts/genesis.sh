#!/usr/bin/env bash
set -euo pipefail

# Soul Chain — Genesis Ceremony (generic)
#
# Creates a signed genesis block from pre-collected agent specs.
# No SSH, no cloud provider references — just local crypto.
#
# Usage:
#   genesis.sh --agents "alice:DIGEST:PUBKEY" "bob:DIGEST:PUBKEY" [options]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="$(dirname "$SCRIPT_DIR")"
SOULCHAIN_HOME="${SOULCHAIN_HOME:-$HOME/enclave/soulchain}"

# Detect python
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
    echo "Usage: genesis.sh --agents SPEC [SPEC ...] [options]"
    echo ""
    echo "Agent spec format: agent_id:soul_hash_digest:pubkey_b64url"
    echo ""
    echo "Options:"
    echo "  --agents SPEC [...]    Agent specs (required, at least 1)"
    echo "  --founder-name NAME    Founder display name (default: Founder)"
    echo "  --founder-key NAME     Founder key name in keys dir (default: founder)"
    echo "  --keys DIR             Keys directory (default: \$SOULCHAIN_HOME/keys)"
    echo "  --out PATH             Output path for genesis.json"
    echo "  --distribute DIR,...   Copy genesis.json to these directories"
    echo "  --dry-run              Show what would happen without doing it"
    echo "  --help                 Show this help"
}

# Defaults
AGENTS=()
FOUNDER_NAME="${SOULCHAIN_FOUNDER_NAME:-Founder}"
FOUNDER_KEY="founder"
KEYS_DIR=""
OUT=""
DISTRIBUTE=""
DRY_RUN=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --agents)
            shift
            while [[ $# -gt 0 && ! "$1" =~ ^-- ]]; do
                AGENTS+=("$1")
                shift
            done
            ;;
        --founder-name) FOUNDER_NAME="$2"; shift 2 ;;
        --founder-key) FOUNDER_KEY="$2"; shift 2 ;;
        --keys) KEYS_DIR="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        --distribute) DISTRIBUTE="$2"; shift 2 ;;
        --dry-run) DRY_RUN=true; shift ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Unknown arg: $1"; usage; exit 1 ;;
    esac
done

if [[ ${#AGENTS[@]} -eq 0 ]]; then
    echo "Error: at least one --agents spec is required"
    usage
    exit 1
fi

# Validate agent specs
for spec in "${AGENTS[@]}"; do
    IFS=':' read -r aid digest pubkey <<< "$spec"
    if [[ -z "$aid" || -z "$digest" || -z "$pubkey" ]]; then
        echo "Error: invalid agent spec '$spec' — expected agent_id:digest:pubkey"
        exit 1
    fi
done

echo "=== Soul Chain Genesis Ceremony ==="
echo ""
echo "Founder: $FOUNDER_NAME"
echo "Agents:  ${#AGENTS[@]}"
for spec in "${AGENTS[@]}"; do
    IFS=':' read -r aid digest _ <<< "$spec"
    echo "  - $aid (hash: ${digest:0:24}...)"
done
echo ""

# Build CLI args
GENESIS_ARGS=(
    "genesis"
    "--founder-key" "$FOUNDER_KEY"
    "--founder-name" "$FOUNDER_NAME"
    "--agents" "${AGENTS[@]}"
    "--json"
)
if [[ -n "$KEYS_DIR" ]]; then
    GENESIS_ARGS+=("--keys" "$KEYS_DIR")
fi
if [[ -n "$OUT" ]]; then
    GENESIS_ARGS+=("--out" "$OUT")
fi

if [[ "$DRY_RUN" == "true" ]]; then
    echo "[DRY RUN] Would create genesis block with:"
    for spec in "${AGENTS[@]}"; do
        IFS=':' read -r aid digest pubkey <<< "$spec"
        echo "  $aid: hash=${digest:0:16}... pubkey=${pubkey:0:16}..."
    done
    exit 0
fi

run_cli "${GENESIS_ARGS[@]}"

GENESIS_FILE="${OUT:-$SOULCHAIN_HOME/genesis.json}"

# Distribute if requested
if [[ -n "$DISTRIBUTE" ]]; then
    echo ""
    echo "Distributing genesis.json..."
    IFS=',' read -ra DIRS <<< "$DISTRIBUTE"
    for dir in "${DIRS[@]}"; do
        dir=$(echo "$dir" | xargs)  # trim whitespace
        mkdir -p "$dir"
        cp "$GENESIS_FILE" "$dir/genesis.json"
        echo "  -> $dir/genesis.json"
    done
fi

echo ""
echo "=== Genesis Ceremony Complete ==="
echo "Genesis block written. Each agent should now create their initial chain entry:"
echo "  python3 cli.py append --soul-path /path/to/SOUL.md --agent-id AGENT_ID \\"
echo "    --genesis $GENESIS_FILE --summary 'Genesis: initial soul hash anchored' --version 1.0.0"
