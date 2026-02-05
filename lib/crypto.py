"""Soul Chain cryptographic primitives.

SHA-256 hashing, Ed25519 signing, canonicalization, JCS serialization.
Single external dependency: PyNaCl (libsodium bindings).
"""

import base64
import hashlib
import json
import os
import stat
import unicodedata
from pathlib import Path

from nacl.encoding import RawEncoder
from nacl.signing import SigningKey, VerifyKey


def canonicalize(text: str) -> bytes:
    """Normalize text to canonical form before hashing.

    1. CRLF -> LF
    2. UTF-8 NFC normalization
    3. Single trailing newline
    4. Encode as UTF-8 bytes
    """
    normalized = text.replace("\r\n", "\n")
    normalized = unicodedata.normalize("NFC", normalized)
    normalized = normalized.rstrip("\n") + "\n"
    return normalized.encode("utf-8")


def _b64url_encode(data: bytes) -> str:
    """Base64url encode without padding."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    """Base64url decode, handling missing padding."""
    padding = 4 - len(s) % 4
    if padding != 4:
        s += "=" * padding
    return base64.urlsafe_b64decode(s)


def hash_bytes(data: bytes) -> dict:
    """SHA-256 hash, returned as structured object with algorithm agility."""
    digest = hashlib.sha256(data).digest()
    return {"alg": "sha256", "digest": _b64url_encode(digest)}


def hash_soul(path: str) -> dict:
    """Canonicalize and hash a SOUL.md file."""
    text = Path(path).read_text(encoding="utf-8")
    canonical = canonicalize(text)
    return hash_bytes(canonical)


def generate_keypair(keys_dir: str, name: str = "agent") -> dict:
    """Generate Ed25519 keypair. Writes {name}.key (private) and {name}.pub.

    Returns dict with pubkey (base64url).
    """
    keys_path = Path(keys_dir)
    keys_path.mkdir(parents=True, exist_ok=True)

    signing_key = SigningKey.generate()
    verify_key = signing_key.verify_key

    private_path = keys_path / f"{name}.key"
    public_path = keys_path / f"{name}.pub"

    # Write private key with restricted permissions
    private_path.write_bytes(signing_key.encode())
    try:
        os.chmod(str(private_path), stat.S_IRUSR | stat.S_IWUSR)  # 0600
    except OSError:
        pass  # Windows doesn't support Unix permissions

    # Write public key
    public_path.write_bytes(verify_key.encode())

    return {"pubkey": _b64url_encode(verify_key.encode())}


def load_keypair(keys_dir: str, name: str = "agent") -> tuple:
    """Load Ed25519 keypair from files. Returns (SigningKey, VerifyKey)."""
    keys_path = Path(keys_dir)
    private_bytes = (keys_path / f"{name}.key").read_bytes()
    signing_key = SigningKey(private_bytes)
    verify_key = signing_key.verify_key
    return signing_key, verify_key


def load_pubkey(path: str) -> VerifyKey:
    """Load a public key from a .pub file."""
    pub_bytes = Path(path).read_bytes()
    return VerifyKey(pub_bytes)


def sign(data: bytes, signing_key: SigningKey) -> dict:
    """Sign data with Ed25519. Returns structured signature object."""
    signed = signing_key.sign(data, encoder=RawEncoder)
    sig_bytes = signed.signature
    pubkey_bytes = signing_key.verify_key.encode()
    return {
        "key_alg": "ed25519",
        "pubkey": _b64url_encode(pubkey_bytes),
        "sig": _b64url_encode(sig_bytes),
    }


def verify(data: bytes, sig_obj: dict) -> bool:
    """Verify an Ed25519 signature. Returns True if valid, False otherwise."""
    try:
        pubkey_bytes = _b64url_decode(sig_obj["pubkey"])
        sig_bytes = _b64url_decode(sig_obj["sig"])
        verify_key = VerifyKey(pubkey_bytes)
        verify_key.verify(data, sig_bytes)
        return True
    except Exception:
        return False


def jcs(obj: dict) -> bytes:
    """JSON Canonicalization Scheme (RFC 8785 subset).

    Deterministic serialization: sorted keys, no whitespace, UTF-8.
    """
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def pubkey_from_signing_key(signing_key: SigningKey) -> str:
    """Extract base64url-encoded public key from a signing key."""
    return _b64url_encode(signing_key.verify_key.encode())
