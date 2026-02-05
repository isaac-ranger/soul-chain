"""Soul Chain event log management.

Append-only hash-chained event log (SOUL.CHAIN.jsonl).
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from . import crypto


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_chain(chain_path: str) -> list:
    """Read all events from a SOUL.CHAIN.jsonl file."""
    path = Path(chain_path)
    if not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").strip().splitlines():
        if line.strip():
            events.append(json.loads(line))
    return events


def _write_event(chain_path: str, event: dict) -> None:
    """Append a single event to the chain file."""
    path = Path(chain_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, sort_keys=True, separators=(",", ":")) + "\n")


def _entry_hash(event: dict) -> dict:
    """Compute the hash of an event (used for chaining)."""
    canonical = crypto.jcs(event)
    return crypto.hash_bytes(canonical)


def create_genesis(agents: list, founder_key, salt: str = None, founder_name: str = "Founder") -> dict:
    """Create genesis block per spec Section 4.2.

    Args:
        agents: list of dicts with agent_id, soul_hash, pubkey
        founder_key: SigningKey for the Founder
        salt: random salt (generated if not provided)
        founder_name: display name for the founder (default: "Founder")

    Returns:
        The signed genesis block dict.
    """
    if salt is None:
        salt = crypto._b64url_encode(os.urandom(32))

    genesis = {
        "protocol": "soulchain/1",
        "event_type": "genesis",
        "seq": 0,
        "timestamp": _now_iso(),
        "founder": {
            "name": founder_name,
            "pubkey": crypto.pubkey_from_signing_key(founder_key),
        },
        "agents": agents,
        "genesis_salt": salt,
        "quorum": {"min_keepers": 3, "verify_threshold": 2},
    }

    # Sign the genesis block
    canonical = crypto.jcs(genesis)
    genesis["founder_signature"] = crypto.sign(canonical, founder_key)

    return genesis


def append_event(
    chain_path: str,
    event_type: str,
    agent_id: str,
    new_soul_hash: dict,
    prev_soul_hash: dict,
    summary: str,
    signing_key,
    soul_version: str = None,
    change_class: str = "mutable",
    genesis_hash: dict = None,
) -> dict:
    """Append a new event to the chain.

    Computes prev_entry_hash from the current chain head and chains the new event.

    Returns the appended event dict.
    """
    events = _read_chain(chain_path)

    if events:
        last = events[-1]
        seq = last["seq"] + 1
        prev_entry = _entry_hash(last)
    else:
        # First event after genesis — chain to genesis hash
        seq = 1
        prev_entry = genesis_hash or {"alg": "sha256", "digest": "GENESIS"}

    event = {
        "protocol": "soulchain/1",
        "event_type": event_type,
        "agent_id": agent_id,
        "seq": seq,
        "timestamp": _now_iso(),
        "prev_entry_hash": prev_entry,
        "prev_soul_hash": prev_soul_hash,
        "new_soul_hash": new_soul_hash,
        "change_class": change_class,
        "summary": summary,
    }

    if soul_version:
        event["soul_version"] = soul_version

    # Sign the event (signature covers everything except the signature itself)
    canonical = crypto.jcs(event)
    event["signature"] = crypto.sign(canonical, signing_key)

    _write_event(chain_path, event)
    return event


def validate_chain(chain_path: str) -> list:
    """Validate the entire chain. Returns list of error strings (empty = valid)."""
    events = _read_chain(chain_path)
    errors = []

    if not events:
        return ["Chain is empty"]

    for i, event in enumerate(events):
        # Verify signature
        sig = event.get("signature") or event.get("founder_signature")
        if sig:
            event_copy = {k: v for k, v in event.items() if k not in ("signature", "founder_signature")}
            canonical = crypto.jcs(event_copy)
            if not crypto.verify(canonical, sig):
                errors.append(f"seq {event.get('seq', i)}: invalid signature")

        # Verify chain linkage (skip first event)
        if i > 0:
            expected_prev = _entry_hash(events[i - 1])
            actual_prev = event.get("prev_entry_hash", {})
            if expected_prev != actual_prev:
                errors.append(
                    f"seq {event.get('seq', i)}: broken chain link "
                    f"(expected {expected_prev.get('digest', '?')[:16]}..., "
                    f"got {actual_prev.get('digest', '?')[:16]}...)"
                )

        # Verify sequence numbers are monotonically increasing
        if i == 0:
            first_seq = event.get("seq", 0)
        else:
            expected_seq = events[i - 1].get("seq", 0) + 1
            if event.get("seq") != expected_seq:
                errors.append(f"index {i}: expected seq {expected_seq}, got {event.get('seq')}")

    return errors


def get_head(chain_path: str) -> dict:
    """Return the latest event's seq and entry_hash."""
    events = _read_chain(chain_path)
    if not events:
        return {"seq": -1, "entry_hash": None}
    last = events[-1]
    return {"seq": last["seq"], "entry_hash": _entry_hash(last)}


def get_event(chain_path: str, seq: int) -> dict:
    """Retrieve a specific event by sequence number."""
    events = _read_chain(chain_path)
    for event in events:
        if event.get("seq") == seq:
            return event
    return None
