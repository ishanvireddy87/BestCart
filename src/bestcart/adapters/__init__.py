"""Adapter registry: discovers every platform adapter in this package.

Adding a platform means adding one module here that defines a concrete PlatformAdapter
subclass with a `name` and a `synthetic` flag. Nothing else needs editing.
"""

import importlib
import inspect
import pkgutil

from bestcart.adapters.base import (
    AdapterError,
    ListingNotFound,
    ListingUnavailable,
    PlatformAdapter,
)

__all__ = [
    "AdapterError",
    "ListingNotFound",
    "ListingUnavailable",
    "PlatformAdapter",
    "discover_adapters",
    "load_adapters",
]

# Modules that hold shared machinery, not platforms.
_INFRASTRUCTURE = {"base", "fixture"}


def _check_declared(cls: type[PlatformAdapter]) -> None:
    name = getattr(cls, "name", None)
    if not isinstance(name, str) or not name.strip():
        raise TypeError(f"{cls.__name__} must define a non-empty class attribute 'name'")
    if not isinstance(getattr(cls, "synthetic", None), bool):
        raise TypeError(f"{cls.__name__} must define class attribute 'synthetic' as True or False")


def discover_adapters(package: str = "bestcart.adapters") -> dict[str, type[PlatformAdapter]]:
    """Return {platform name: adapter class}, sorted by name.

    Every module in the package (except shared infrastructure) is scanned for concrete
    PlatformAdapter subclasses defined in that module.
    """
    root = importlib.import_module(package)
    found: dict[str, type[PlatformAdapter]] = {}
    for module_info in pkgutil.iter_modules(root.__path__):
        if module_info.name in _INFRASTRUCTURE:
            continue
        module = importlib.import_module(f"{package}.{module_info.name}")
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if cls.__module__ != module.__name__ or not issubclass(cls, PlatformAdapter):
                continue
            if inspect.isabstract(cls):
                continue
            _check_declared(cls)
            if cls.name in found:
                raise TypeError(f"two adapters claim the platform name {cls.name!r}")
            found[cls.name] = cls
    return dict(sorted(found.items()))


def load_adapters(package: str = "bestcart.adapters") -> dict[str, PlatformAdapter]:
    """Instantiate every discovered adapter with no arguments."""
    return {name: cls() for name, cls in discover_adapters(package).items()}
