"""Soul Chain git relay transport.

Phase 1 transport: git repositories as message relays.
Uses subprocess calls to git (no external Python dependencies).
"""

import json
import os
import subprocess
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path


class GitTransport:
    """Git-based message relay for Soul Chain verification."""

    def __init__(self, own_repo: str, peer_repos: dict = None, branch: str = "main"):
        """Configure transport.

        Args:
            own_repo: path to this agent's relay repo (local clone)
            peer_repos: dict of {peer_name: repo_path} for peer relay repos
            branch: git branch to use
        """
        self.own_repo = Path(own_repo)
        self.peer_repos = {k: Path(v) for k, v in (peer_repos or {}).items()}
        self.branch = branch

    def _git(self, repo_path: str, *args) -> subprocess.CompletedProcess:
        """Run a git command in a repo directory."""
        cmd = ["git", "-C", str(repo_path)] + list(args)
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30)

    def push_message(self, msg: dict, msg_type: str = "outbox") -> str:
        """Write a message to outbox/ and push.

        Returns the message file path relative to repo.
        """
        outbox = self.own_repo / msg_type
        outbox.mkdir(parents=True, exist_ok=True)

        # Filename: timestamp-msgtype-msgid.json
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        msg_id = msg.get("msg_id", "unknown")[:8]
        filename = f"{ts}-{msg.get('msg_type', 'msg')}-{msg_id}.json"

        filepath = outbox / filename
        filepath.write_text(
            json.dumps(msg, sort_keys=True, indent=2),
            encoding="utf-8",
        )

        # Git add, commit, push
        rel_path = f"{msg_type}/{filename}"
        self._git(self.own_repo, "add", rel_path)
        self._git(self.own_repo, "commit", "-m", f"soul-chain: {msg.get('msg_type', 'message')}")
        self._git(self.own_repo, "push", "origin", self.branch)

        return rel_path

    def push_chain(self, chain_path: str) -> None:
        """Copy chain file to relay repo and push."""
        src = Path(chain_path)
        if not src.exists():
            return

        chain_dir = self.own_repo / "chain"
        chain_dir.mkdir(parents=True, exist_ok=True)
        dest = chain_dir / src.name

        dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

        self._git(self.own_repo, "add", f"chain/{src.name}")
        self._git(self.own_repo, "commit", "-m", "soul-chain: update chain")
        self._git(self.own_repo, "push", "origin", self.branch)

    def poll_peer(self, peer_name: str, since: str = None) -> list:
        """Pull a peer's relay repo and read outbox messages.

        Args:
            peer_name: name of the peer (key in peer_repos)
            since: ISO timestamp — only return messages after this time

        Returns list of message dicts, sorted by timestamp.
        """
        if peer_name not in self.peer_repos:
            return []

        peer_repo = self.peer_repos[peer_name]

        # Git pull
        self._git(peer_repo, "pull", "origin", self.branch)

        # Read outbox
        outbox = peer_repo / "outbox"
        if not outbox.exists():
            return []

        messages = []
        for f in sorted(outbox.glob("*.json")):
            try:
                msg = json.loads(f.read_text(encoding="utf-8"))
                if since:
                    msg_ts = msg.get("timestamp", "")
                    if msg_ts <= since:
                        continue
                messages.append(msg)
            except (json.JSONDecodeError, OSError):
                continue

        return messages

    def prune_outbox(self, days: int = 7) -> int:
        """Remove outbox messages older than N days. Returns count of pruned files."""
        outbox = self.own_repo / "outbox"
        if not outbox.exists():
            return 0

        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        pruned = 0

        for f in outbox.glob("*.json"):
            try:
                msg = json.loads(f.read_text(encoding="utf-8"))
                msg_ts = msg.get("timestamp", "")
                if msg_ts and msg_ts < cutoff.strftime("%Y-%m-%dT%H:%M:%SZ"):
                    f.unlink()
                    pruned += 1
            except (json.JSONDecodeError, OSError):
                continue

        if pruned > 0:
            self._git(self.own_repo, "add", "-A")
            self._git(self.own_repo, "commit", "-m", f"soul-chain: prune {pruned} old outbox messages")
            self._git(self.own_repo, "push", "origin", self.branch)

        return pruned
