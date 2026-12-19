"""Hosted mode must make real-data sources impossible, not just switched off."""

import pytest

from bestcart.adapters.base import AdapterError, PlatformAdapter
from bestcart.config import ConfigError, Flags, is_hosted
from bestcart.sources import build_adapters


class LiveInstamart(PlatformAdapter):
    name = "Instamart"
    synthetic = False

    def search(self, query, limit=10):
        return []

    def get_quote(self, lines):
        raise NotImplementedError

    def get_offers(self):
        return []


def test_hosted_is_off_for_blank_and_local() -> None:
    assert is_hosted({}) is False
    assert is_hosted({"BESTCART_ENV": ""}) is False
    assert is_hosted({"BESTCART_ENV": "local"}) is False


def test_hosted_ignores_case_and_spaces() -> None:
    assert is_hosted({"BESTCART_ENV": " Hosted "}) is True


def test_an_unknown_environment_name_is_an_error() -> None:
    with pytest.raises(ConfigError, match="local or hosted"):
        is_hosted({"BESTCART_ENV": "prod"})


def test_hosted_with_every_flag_off_is_fine() -> None:
    assert Flags.from_env({"BESTCART_ENV": "hosted"}).enabled() == ()


def test_hosted_refuses_a_real_data_flag() -> None:
    env = {"BESTCART_ENV": "hosted", "BESTCART_ENABLE_INSTAMART_MCP": "true"}
    with pytest.raises(ConfigError, match="instamart_mcp"):
        Flags.from_env(env)


def test_local_allows_real_data_flags() -> None:
    env = {"BESTCART_ENV": "local", "BESTCART_ENABLE_INSTAMART_MCP": "true"}
    assert Flags.from_env(env).enabled() == ("instamart_mcp",)


def test_is_hosted_reads_the_process_environment(monkeypatch) -> None:
    monkeypatch.setenv("BESTCART_ENV", "hosted")
    assert is_hosted() is True


def test_build_adapters_refuses_a_live_adapter_when_hosted(monkeypatch) -> None:
    monkeypatch.setenv("BESTCART_ENV", "hosted")
    with pytest.raises(AdapterError, match="Instamart"):
        build_adapters(Flags(instamart_mcp=True), {"Instamart": LiveInstamart})


def test_build_adapters_with_fixtures_only_works_when_hosted(monkeypatch) -> None:
    monkeypatch.setenv("BESTCART_ENV", "hosted")
    adapters = build_adapters(Flags())
    assert adapters
    assert all(adapter.synthetic for adapter in adapters.values())
