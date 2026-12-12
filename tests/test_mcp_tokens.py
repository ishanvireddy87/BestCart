import json
from pathlib import Path

import pytest

from bestcart.mcp_client.tokens import Token, TokenStore, TokenStoreError, default_token_path


def test_expired_uses_a_skew():
    token = Token("a", None, 1000.0)
    assert not token.expired(now=900.0)
    assert token.expired(now=950.0)
    assert not Token("a").expired(now=1e12)


def test_round_trip_and_multiple_keys(tmp_path):
    store = TokenStore(tmp_path / "tokens.json")
    store.save("food", Token("A1", "R1", 5.0))
    store.save("im", Token("A2"))
    assert store.load("food") == Token("A1", "R1", 5.0)
    assert store.load("im") == Token("A2", None, None)


def test_missing_file_and_missing_key_load_none(tmp_path):
    store = TokenStore(tmp_path / "tokens.json")
    assert store.load("food") is None
    store.save("im", Token("A"))
    assert store.load("food") is None


def test_delete(tmp_path):
    store = TokenStore(tmp_path / "tokens.json")
    store.save("food", Token("A"))
    store.delete("food")
    store.delete("food")
    assert store.load("food") is None


def test_refuses_a_path_inside_a_git_repo(tmp_path):
    (tmp_path / ".git").mkdir()
    with pytest.raises(TokenStoreError, match="git repository"):
        TokenStore(tmp_path / "sub" / "tokens.json")


def test_invalid_json_and_wrong_shape(tmp_path):
    path = tmp_path / "tokens.json"
    store = TokenStore(path)
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(TokenStoreError, match="not valid JSON"):
        store.load("food")
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(TokenStoreError, match="JSON object"):
        store.load("food")


@pytest.mark.parametrize("entry", [{}, "text"])
def test_malformed_entry(tmp_path, entry):
    path = tmp_path / "tokens.json"
    path.write_text(json.dumps({"food": entry}), encoding="utf-8")
    with pytest.raises(TokenStoreError, match="malformed"):
        TokenStore(path).load("food")


def test_default_path_uses_override_then_home(monkeypatch, tmp_path):
    monkeypatch.setenv("BESTCART_TOKEN_FILE", str(tmp_path / "custom.json"))
    assert default_token_path() == tmp_path / "custom.json"
    monkeypatch.delenv("BESTCART_TOKEN_FILE")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert default_token_path() == tmp_path / ".bestcart" / "tokens.json"
    assert TokenStore().path == tmp_path / ".bestcart" / "tokens.json"
