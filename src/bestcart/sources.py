"""Chooses fixture or real adapters from the feature flags.

Real adapters live outside bestcart.adapters on purpose: that package is auto-discovered
and every class in it is instantiated with no arguments, so a real adapter placed there
would be created whatever the flags say.
"""

from collections.abc import Callable, Mapping

from bestcart.adapters import AdapterError, PlatformAdapter, load_adapters
from bestcart.config import Flags, is_hosted
from bestcart.realdata.factory import build_instamart

# Platform name -> the flag that switches its real adapter on.
# Zomato has no entry: it does not allow third-party apps on its MCP.
PLATFORM_FLAGS = {"Swiggy": "swiggy_mcp", "Instamart": "instamart_mcp"}

# Platform name -> zero-argument factory for its real adapter. Step 7.2 fills this in.
REAL_FACTORIES: dict[str, Callable[[], PlatformAdapter]] = {"Instamart": build_instamart}


def build_adapters(
    flags: Flags | None = None,
    factories: Mapping[str, Callable[[], PlatformAdapter]] | None = None,
) -> dict[str, PlatformAdapter]:
    """Fixture adapters for every platform, with real ones swapped in where a flag is on."""
    flags = Flags.from_env() if flags is None else flags
    real = REAL_FACTORIES if factories is None else factories
    adapters = load_adapters()
    for platform, flag in PLATFORM_FLAGS.items():
        if not getattr(flags, flag):
            continue
        factory = real.get(platform)
        if factory is None:
            raise AdapterError(f"{flag} is on but no real adapter exists for {platform}")
        adapter = factory()
        if adapter.synthetic:
            raise AdapterError(f"the real adapter for {platform} reports synthetic=True")
        adapters[platform] = adapter
    if is_hosted():
        live = sorted(name for name, adapter in adapters.items() if not adapter.synthetic)
        if live:
            raise AdapterError(f"hosted mode is synthetic-only, but these are live: {live}")
    return adapters
