"""Soul Chain peer/keeper management.

Handles peer state, verification requests/responses, and audit logging.
"""

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import crypto


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_peer(peers_dir: str, name: str) -> dict:
    """Load a peer's pinned state (pubkey, last known soul hash, log head)."""
    path = Path(peers_dir) / f"{name}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_peer(peers_dir: str, name: str, pubkey: str, soul_hash: dict, log_head: dict) -> None:
    """Update a peer's pinned state."""
    path = Path(peers_dir)
    path.mkdir(parents=True, exist_ok=True)
    peer_file = path / f"{name}.json"
    peer_data = {
        "agent_id": name,
        "pubkey": pubkey,
        "soul_hash": soul_hash,
        "log_head": log_head,
        "last_verified": _now_iso(),
    }
    peer_file.write_text(json.dumps(peer_data, indent=2), encoding="utf-8")


def create_verify_request(keeper_id: str, agent_id: str) -> dict:
    """Create a verification request message with random nonce."""
    nonce = crypto._b64url_encode(os.urandom(24))
    return {
        "protocol": "soulchain/1",
        "msg_type": "verify_request",
        "msg_id": str(uuid.uuid4()),
        "timestamp": _now_iso(),
        "keeper_id": keeper_id,
        "agent_id": agent_id,
        "nonce": nonce,
        "want": ["soul_hash", "log_head", "latest_event"],
    }


def create_verify_response(
    agent_id: str,
    keeper_id: str,
    nonce: str,
    soul_hash: dict,
    log_head: dict,
    latest_event: dict,
    signing_key,
) -> dict:
    """Create a signed verification response."""
    response = {
        "protocol": "soulchain/1",
        "msg_type": "verify_response",
        "msg_id": str(uuid.uuid4()),
        "timestamp": _now_iso(),
        "agent_id": agent_id,
        "keeper_id": keeper_id,
        "nonce": nonce,
        "soul_hash": soul_hash,
        "log_head": log_head,
        "latest_event": latest_event,
    }
    canonical = crypto.jcs(response)
    response["signature"] = crypto.sign(canonical, signing_key)
    return response


def validate_verify_response(response: dict, request: dict, peer_pubkey: str) -> str:
    """Validate a verification response against a request.

    Returns state: "OK", "STALE", "SUSPICIOUS", or "SIGNATURE_INVALID".
    """
    # Check nonce echo
    if response.get("nonce") != request.get("nonce"):
        return "SUSPICIOUS"

    # Check agent_id matches
    if response.get("agent_id") != request.get("agent_id"):
        return "SUSPICIOUS"

    # Verify signature
    sig = response.get("signature")
    if not sig:
        return "SIGNATURE_INVALID"

    # Verify the signing pubkey matches the pinned peer key
    if sig.get("pubkey") != peer_pubkey:
        return "SUSPICIOUS"

    response_copy = {k: v for k, v in response.items() if k != "signature"}
    canonical = crypto.jcs(response_copy)
    if not crypto.verify(canonical, sig):
        return "SIGNATURE_INVALID"

    return "OK"


def record_audit(audit_dir: str, event: dict) -> None:
    """Append a verification event to the audit log."""
    path = Path(audit_dir)
    path.mkdir(parents=True, exist_ok=True)
    audit_file = path / "verify_audit.jsonl"
    entry = {
        "timestamp": _now_iso(),
        **event,
    }
    with open(audit_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n")
