"""Token storage. The file must live outside any git repository."""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


class TokenStoreError(Exception):
    """The token file is unusable or in an unsafe place."""


@dataclass(frozen=True)
class Token:
    access_token: str
    refresh_token: str | None = None
    expires_at: float | None = None  # epoch seconds; None means "no expiry given"

    def expired(self, now: float, skew: float = 60.0) -> bool:
        """True if the token is expired or will be within `skew` seconds."""
        return self.expires_at is not None and now >= self.expires_at - skew


def default_token_path() -> Path:
    override = os.environ.get("BESTCART_TOKEN_FILE")
    return Path(override) if override else Path.home() / ".bestcart" / "tokens.json"


def _inside_git_repo(path: Path) -> bool:
    return any((parent / ".git").exists() for parent in path.resolve().parents)


class TokenStore:
    """A small JSON file of {key: token}, written with owner-only permissions."""

    def __init__(self, path: Path | None = None) -> None:
        chosen = default_token_path() if path is None else path
        if _inside_git_repo(chosen):
            raise TokenStoreError(f"refusing to keep tokens inside a git repository: {chosen}")
        self.path = chosen

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise TokenStoreError(f"token file is not valid JSON: {self.path}") from exc
        if not isinstance(data, dict):
            raise TokenStoreError(f"token file must hold a JSON object: {self.path}")
        return data

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_name(self.path.name + ".tmp")
        temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.chmod(temp, 0o600)
        temp.replace(self.path)

    def load(self, key: str) -> Token | None:
        entry = self._read().get(key)
        if entry is None:
            return None
        try:
            return Token(entry["access_token"], entry.get("refresh_token"), entry.get("expires_at"))
        except (KeyError, TypeError, AttributeError) as exc:
            raise TokenStoreError(f"token entry {key!r} is malformed") from exc

    def save(self, key: str, token: Token) -> None:
        data = self._read()
        data[key] = asdict(token)
        self._write(data)

    def delete(self, key: str) -> None:
        data = self._read()
        if data.pop(key, None) is not None:
            self._write(data)
