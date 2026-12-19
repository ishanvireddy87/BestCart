"""Feature flags for real-data sources (Step 7). Every flag is off unless set explicitly."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

# Flag field -> environment variable.
FLAG_VARS = {
    "swiggy_mcp": "BESTCART_ENABLE_SWIGGY_MCP",
    "instamart_mcp": "BESTCART_ENABLE_INSTAMART_MCP",
    "screenshot_capture": "BESTCART_ENABLE_SCREENSHOT_CAPTURE",
}

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"", "0", "false", "no", "off"}

HOSTED_VAR = "BESTCART_ENV"


class ConfigError(ValueError):
    """A flag has a value that is neither clearly on nor clearly off."""


def _parse_flag(var: str, raw: str) -> bool:
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise ConfigError(f"{var} must be true or false, got {raw!r}")


def is_hosted(env: Mapping[str, str] | None = None) -> bool:
    """True when BESTCART_ENV is "hosted". Anything but local, hosted or blank is an error."""
    source = os.environ if env is None else env
    value = source.get(HOSTED_VAR, "").strip().lower()
    if value in {"", "local"}:
        return False
    if value == "hosted":
        return True
    raise ConfigError(f"{HOSTED_VAR} must be local or hosted, got {value!r}")


@dataclass(frozen=True)
class Flags:
    """Which real-data sources are switched on. The default is all off."""

    swiggy_mcp: bool = False
    instamart_mcp: bool = False
    screenshot_capture: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Flags":
        """Read flags from `env` (default: os.environ). A malformed value raises, not guesses."""
        source = os.environ if env is None else env
        values = {name: _parse_flag(var, source.get(var, "")) for name, var in FLAG_VARS.items()}
        flags = cls(**values)
        if is_hosted(source) and flags.enabled():
            raise ConfigError(
                "hosted mode is synthetic-only, but these real-data flags are on: "
                + ", ".join(flags.enabled())
            )
        return flags

    def enabled(self) -> tuple[str, ...]:
        """Names of the flags that are on, in a fixed order."""
        return tuple(name for name in FLAG_VARS if getattr(self, name))
