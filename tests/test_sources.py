import pytest

from bestcart.adapters import AdapterError, PlatformAdapter, load_adapters
from bestcart.config import FLAG_VARS, Flags
from bestcart.sources import build_adapters


class _RealStub(PlatformAdapter):
    name = "Swiggy"
    synthetic = False

    def search(self, query, limit=10):
        return []

    def get_quote(self, lines):
        raise NotImplementedError

    def get_offers(self):
        return []


class _SyntheticStub(_RealStub):
    synthetic = True


def test_all_flags_off_returns_fixture_adapters_only():
    adapters = build_adapters(Flags(), {})
    assert set(adapters) == set(load_adapters())
    assert all(adapter.synthetic for adapter in adapters.values())


def test_flags_none_reads_environment_and_defaults_to_off(monkeypatch):
    for var in FLAG_VARS.values():
        monkeypatch.delenv(var, raising=False)
    assert all(a.synthetic for a in build_adapters().values())


def test_screenshot_flag_alone_changes_no_platform():
    adapters = build_adapters(Flags(screenshot_capture=True), {})
    assert all(adapter.synthetic for adapter in adapters.values())


def test_flag_on_without_real_adapter_fails_loudly():
    with pytest.raises(AdapterError, match="no real adapter exists for Swiggy"):
        build_adapters(Flags(swiggy_mcp=True), {})


def test_flag_on_swaps_in_the_real_adapter():
    adapters = build_adapters(Flags(swiggy_mcp=True), {"Swiggy": _RealStub})
    assert isinstance(adapters["Swiggy"], _RealStub)
    others = [a for name, a in adapters.items() if name != "Swiggy"]
    assert others and all(a.synthetic for a in others)


def test_real_adapter_must_not_claim_synthetic():
    with pytest.raises(AdapterError, match="synthetic=True"):
        build_adapters(Flags(swiggy_mcp=True), {"Swiggy": _SyntheticStub})


def test_instamart_flag_swaps_in_the_real_adapter():
    class _InstamartStub(_RealStub):
        name = "Instamart"

    adapters = build_adapters(Flags(instamart_mcp=True), {"Instamart": _InstamartStub})
    assert isinstance(adapters["Instamart"], _InstamartStub)
