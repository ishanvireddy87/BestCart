import pytest

from bestcart.config import FLAG_VARS, ConfigError, Flags


def test_defaults_are_all_off():
    flags = Flags()
    assert flags.enabled() == ()


def test_from_env_empty_is_all_off():
    assert Flags.from_env({}).enabled() == ()


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", " yes ", "on"])
def test_truthy_values(raw):
    flags = Flags.from_env({"BESTCART_ENABLE_SWIGGY_MCP": raw})
    assert flags.swiggy_mcp is True
    assert flags.enabled() == ("swiggy_mcp",)


@pytest.mark.parametrize("raw", ["", "0", "false", "False", "no", "off"])
def test_falsy_values(raw):
    assert Flags.from_env({"BESTCART_ENABLE_INSTAMART_MCP": raw}).instamart_mcp is False


def test_malformed_value_raises_and_names_the_variable():
    with pytest.raises(ConfigError, match="BESTCART_ENABLE_SWIGGY_MCP"):
        Flags.from_env({"BESTCART_ENABLE_SWIGGY_MCP": "maybe"})


def test_from_env_reads_os_environ(monkeypatch):
    for var in FLAG_VARS.values():
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("BESTCART_ENABLE_SCREENSHOT_CAPTURE", "true")
    assert Flags.from_env().enabled() == ("screenshot_capture",)
