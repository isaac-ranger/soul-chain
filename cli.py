#!/usr/bin/env python3
"""Soul Chain CLI — cryptographic identity verification for autonomous agents.

Usage: python3 cli.py <command> [options]

Commands:
    init        Initialize $SOULCHAIN_HOME directory structure
    keygen      Generate Ed25519 keypair
    hash        Canonicalize and hash a SOUL.md file
    genesis     Create genesis block (Founder only)
    append      Add event to chain
    verify      Run verification cycle against a peer
    status      Show chain health
    challenge   Issue a challenge
"""

import argparse
import json
import os
import sys
from pathlib import Path

# Add parent dir to path so lib/ is importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import crypto, chain, keeper


def get_soulchain_home() -> Path:
    """Get $SOULCHAIN_HOME, with platform-specific defaults."""
    env_home = os.environ.get("SOULCHAIN_HOME")
    if env_home:
        return Path(env_home)

    # Platform defaults
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "soulchain"
    else:
        return Path.home() / "enclave" / "soulchain"


def cmd_init(args):
    """Initialize $SOULCHAIN_HOME directory structure."""
    home = get_soulchain_home()
    dirs = ["keys", "peers", "chain", "audit"]
    for d in dirs:
        (home / d).mkdir(parents=True, exist_ok=True)
    print(f"Initialized Soul Chain home: {home}")
    for d in dirs:
        print(f"  {home / d}/")


def cmd_keygen(args):
    """Generate Ed25519 keypair."""
    home = get_soulchain_home()
    keys_dir = args.out or str(home / "keys")
    name = args.name or "agent"

    result = crypto.generate_keypair(keys_dir, name)
    print(f"Keypair generated in: {keys_dir}")
    print(f"  Private key: {keys_dir}/{name}.key")
    print(f"  Public key:  {keys_dir}/{name}.pub")
    print(f"  Pubkey (base64url): {result['pubkey']}")


def cmd_hash(args):
    """Canonicalize and hash a SOUL.md file."""
    result = crypto.hash_soul(args.path)
    if args.json:
        print(json.dumps(result))
    else:
        print(f"Algorithm: {result['alg']}")
        print(f"Digest:    {result['digest']}")


def cmd_genesis(args):
    """Create genesis block (Founder only)."""
    home = get_soulchain_home()
    keys_dir = args.keys or str(home / "keys")
    founder_name = args.founder_key or "founder"

    # Load founder key
    founder_signing, _ = crypto.load_keypair(keys_dir, founder_name)

    # Build agents list from provided args
    agents = []
    for agent_spec in args.agents:
        parts = agent_spec.split(":")
        if len(parts) != 3:
            print(f"Error: agent spec must be 'agent_id:soul_hash_digest:pubkey_b64url', got: {agent_spec}")
            sys.exit(1)
        agent_id, soul_digest, pubkey = parts
        agents.append({
            "agent_id": agent_id,
            "soul_hash": {"alg": "sha256", "digest": soul_digest},
            "pubkey": pubkey,
        })

    genesis_block = chain.create_genesis(agents, founder_signing, args.salt, founder_name=args.founder_name)

    # Write genesis.json
    out_path = Path(args.out) if args.out else home / "genesis.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(genesis_block, indent=2), encoding="utf-8")
    print(f"Genesis block written to: {out_path}")

    if args.json:
        print(json.dumps(genesis_block, indent=2))


def cmd_append(args):
    """Append an event to the chain."""
    home = get_soulchain_home()
    chain_path = args.chain or str(home / "chain" / "SOUL.CHAIN.jsonl")
    keys_dir = args.keys or str(home / "keys")

    signing_key, _ = crypto.load_keypair(keys_dir, args.key_name or "agent")

    # Hash the current SOUL.md
    new_hash = crypto.hash_soul(args.soul_path)

    # Get prev soul hash
    prev_hash = {"alg": "sha256", "digest": args.prev_hash} if args.prev_hash else new_hash

    # Genesis hash for first event
    genesis_hash = None
    if args.genesis:
        genesis_data = json.loads(Path(args.genesis).read_text(encoding="utf-8"))
        genesis_canonical = crypto.jcs({k: v for k, v in genesis_data.items() if k != "founder_signature"})
        genesis_hash = crypto.hash_bytes(genesis_canonical)

    event = chain.append_event(
        chain_path=chain_path,
        event_type=args.event_type or "soul_update",
        agent_id=args.agent_id,
        new_soul_hash=new_hash,
        prev_soul_hash=prev_hash,
        summary=args.summary or "Soul update",
        signing_key=signing_key,
        soul_version=args.version,
        change_class=args.change_class or "mutable",
        genesis_hash=genesis_hash,
    )

    print(f"Event appended: seq={event['seq']}, type={event['event_type']}")
    if args.json:
        print(json.dumps(event, indent=2))


def cmd_verify(args):
    """Run verification cycle against a peer."""
    home = get_soulchain_home()
    peers_dir = str(home / "peers")
    audit_dir = str(home / "audit")

    # Load peer info
    peer = keeper.load_peer(peers_dir, args.peer)
    if not peer:
        print(f"Error: no pinned peer '{args.peer}' in {peers_dir}")
        sys.exit(1)

    # Create verification request
    my_agent_id = args.agent_id or "unknown"
    request = keeper.create_verify_request(my_agent_id, peer["agent_id"])

    print(f"Verification request for: {peer['agent_id']}")
    print(f"  Nonce: {request['nonce'][:16]}...")
    print(f"  Peer last verified: {peer.get('last_verified', 'never')}")
    print(f"  Peer soul hash: {peer.get('soul_hash', {}).get('digest', 'unknown')[:24]}...")

    if args.json:
        print(json.dumps(request, indent=2))

    # Record audit
    keeper.record_audit(audit_dir, {
        "action": "verify_request_created",
        "peer": args.peer,
        "request_id": request["msg_id"],
    })


def cmd_status(args):
    """Show chain health."""
    home = get_soulchain_home()
    chain_path = args.chain or str(home / "chain" / "SOUL.CHAIN.jsonl")
    peers_dir = home / "peers"

    # Chain status
    head = chain.get_head(chain_path)
    errors = chain.validate_chain(chain_path)

    print("=== Soul Chain Status ===")
    print(f"Home: {home}")
    print()

    # Genesis
    genesis_path = home / "genesis.json"
    if genesis_path.exists():
        genesis = json.loads(genesis_path.read_text(encoding="utf-8"))
        print(f"Genesis: {genesis.get('timestamp', 'unknown')}")
        print(f"  Agents: {', '.join(a['agent_id'] for a in genesis.get('agents', []))}")
    else:
        print("Genesis: NOT FOUND")

    print()
    print(f"Chain: {chain_path}")
    if head["seq"] >= 0:
        from lib.chain import _read_chain
        event_count = len(_read_chain(chain_path))
        print(f"  Length: {event_count} event{'s' if event_count != 1 else ''}")
        print(f"  Head: seq={head['seq']}, hash={head['entry_hash']['digest'][:24]}...")
    else:
        print("  Chain is empty")

    if errors:
        print(f"  ERRORS ({len(errors)}):")
        for e in errors:
            print(f"    - {e}")
    else:
        print("  Integrity: VALID")

    # Peers
    print()
    print("Peers:")
    if peers_dir.exists():
        for f in peers_dir.glob("*.json"):
            peer = json.loads(f.read_text(encoding="utf-8"))
            print(f"  {peer.get('agent_id', f.stem)}:")
            print(f"    Pubkey: {peer.get('pubkey', '?')[:24]}...")
            print(f"    Soul hash: {peer.get('soul_hash', {}).get('digest', '?')[:24]}...")
            print(f"    Last verified: {peer.get('last_verified', 'never')}")
    else:
        print("  No peers configured")

    # Audit
    audit_path = home / "audit" / "verify_audit.jsonl"
    if audit_path.exists():
        lines = audit_path.read_text(encoding="utf-8").strip().splitlines()
        print(f"\nAudit log: {len(lines)} entries")
        if lines:
            last = json.loads(lines[-1])
            print(f"  Last entry: {last.get('timestamp', '?')} — {last.get('action', '?')}")
    else:
        print("\nAudit log: empty")


def cmd_challenge(args):
    """Issue a challenge against a peer."""
    home = get_soulchain_home()
    keys_dir = args.keys or str(home / "keys")
    audit_dir = str(home / "audit")

    signing_key, _ = crypto.load_keypair(keys_dir, args.key_name or "agent")

    challenge_event = {
        "protocol": "soulchain/1",
        "msg_type": "challenge",
        "timestamp": crypto._b64url_encode(os.urandom(1)),  # placeholder
        "challenger": args.agent_id,
        "target": args.peer,
        "reason": args.reason,
    }
    # Proper timestamp
    from datetime import datetime, timezone
    challenge_event["timestamp"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    canonical = crypto.jcs(challenge_event)
    challenge_event["signature"] = crypto.sign(canonical, signing_key)

    print(f"Challenge issued against: {args.peer}")
    print(f"  Reason: {args.reason}")
    print(f"  Signed by: {args.agent_id}")

    keeper.record_audit(audit_dir, {
        "action": "challenge_issued",
        "target": args.peer,
        "reason": args.reason,
    })

    if args.json:
        print(json.dumps(challenge_event, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Soul Chain — cryptographic identity verification for autonomous agents",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # init
    subparsers.add_parser("init", help="Initialize $SOULCHAIN_HOME directory structure")

    # keygen
    p_keygen = subparsers.add_parser("keygen", help="Generate Ed25519 keypair")
    p_keygen.add_argument("--out", help="Output directory for keys")
    p_keygen.add_argument("--name", default="agent", help="Key name (default: agent)")

    # hash
    p_hash = subparsers.add_parser("hash", help="Canonicalize and hash a SOUL.md")
    p_hash.add_argument("path", help="Path to SOUL.md file")
    p_hash.add_argument("--json", action="store_true", help="JSON output")

    # genesis
    p_genesis = subparsers.add_parser("genesis", help="Create genesis block (Founder only)")
    p_genesis.add_argument("--keys", help="Keys directory")
    p_genesis.add_argument("--founder-key", default="founder", help="Founder key name")
    p_genesis.add_argument("--agents", nargs="+", required=True,
                           help="Agent specs: agent_id:soul_digest:pubkey (repeatable)")
    p_genesis.add_argument("--founder-name", default="Founder", help="Founder display name (default: Founder)")
    p_genesis.add_argument("--salt", help="Genesis salt (random if omitted)")
    p_genesis.add_argument("--out", help="Output path for genesis.json")
    p_genesis.add_argument("--json", action="store_true", help="Print JSON output")

    # append
    p_append = subparsers.add_parser("append", help="Append event to chain")
    p_append.add_argument("--chain", help="Path to SOUL.CHAIN.jsonl")
    p_append.add_argument("--keys", help="Keys directory")
    p_append.add_argument("--key-name", default="agent", help="Signing key name")
    p_append.add_argument("--soul-path", required=True, help="Path to current SOUL.md")
    p_append.add_argument("--agent-id", required=True, help="This agent's ID")
    p_append.add_argument("--event-type", default="soul_update", help="Event type")
    p_append.add_argument("--prev-hash", help="Previous soul hash digest")
    p_append.add_argument("--summary", default="Soul update", help="Change summary")
    p_append.add_argument("--version", help="Soul version (semver)")
    p_append.add_argument("--change-class", default="mutable", help="Change class")
    p_append.add_argument("--genesis", help="Path to genesis.json (for first event)")
    p_append.add_argument("--json", action="store_true", help="Print JSON output")

    # verify
    p_verify = subparsers.add_parser("verify", help="Run verification against a peer")
    p_verify.add_argument("--peer", required=True, help="Peer name")
    p_verify.add_argument("--agent-id", help="This agent's ID")
    p_verify.add_argument("--json", action="store_true", help="JSON output")

    # status
    p_status = subparsers.add_parser("status", help="Show chain health")
    p_status.add_argument("--chain", help="Path to SOUL.CHAIN.jsonl")

    # challenge
    p_challenge = subparsers.add_parser("challenge", help="Issue a challenge")
    p_challenge.add_argument("--peer", required=True, help="Target peer name")
    p_challenge.add_argument("--reason", required=True, help="Challenge reason")
    p_challenge.add_argument("--agent-id", required=True, help="This agent's ID")
    p_challenge.add_argument("--keys", help="Keys directory")
    p_challenge.add_argument("--key-name", default="agent", help="Signing key name")
    p_challenge.add_argument("--json", action="store_true", help="JSON output")

    args = parser.parse_args()

    commands = {
        "init": cmd_init,
        "keygen": cmd_keygen,
        "hash": cmd_hash,
        "genesis": cmd_genesis,
        "append": cmd_append,
        "verify": cmd_verify,
        "status": cmd_status,
        "challenge": cmd_challenge,
    }

    commands[args.command](args)


if __name__ == "__main__":
    main()
