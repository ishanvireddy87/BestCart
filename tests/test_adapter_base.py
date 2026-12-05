"""Tests for the adapter interface and discovery."""

import importlib
from collections.abc import Callable
from pathlib import Path

import pytest

from bestcart.adapters import (
    AdapterError,
    ListingNotFound,
    ListingUnavailable,
    PlatformAdapter,
    discover_adapters,
    load_adapters,
)


def adapter_source(
    class_name: str, *, name: str | None = None, synthetic: bool | None = True
) -> str:
    """Python source for a minimal concrete adapter module."""
    lines = [f"class {class_name}(PlatformAdapter):"]
    if name is not None:
        lines.append(f'    name = "{name}"')
    if synthetic is not None:
        lines.append(f"    synthetic = {synthetic}")
    lines += [
        "    def search(self, query, limit=10):",
        "        return []",
        "    def get_quote(self, lines):",
        "        raise NotImplementedError",
        "    def get_offers(self):",
        "        return []",
    ]
    return "from bestcart.adapters.base import PlatformAdapter\n\n" + "\n".join(lines) + "\n"


@pytest.fixture
def make_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[[dict[str, str]], str]:
    """Create a throwaway package of adapter modules and return its import name."""
    package = f"pkg_{tmp_path.name}"

    def build(modules: dict[str, str]) -> str:
        root = tmp_path / package
        root.mkdir()
        (root / "__init__.py").write_text("")
        for module_name, source in modules.items():
            (root / f"{module_name}.py").write_text(source.replace("__PKG__", package))
        monkeypatch.syspath_prepend(str(tmp_path))
        importlib.invalidate_caches()
        return package

    return build


def test_platform_adapter_is_abstract() -> None:
    with pytest.raises(TypeError):
        PlatformAdapter()


def test_adapter_missing_a_method_cannot_be_instantiated() -> None:
    class Incomplete(PlatformAdapter):
        name = "Incomplete"
        synthetic = True

        def search(self, query, limit=10):
            return []

        def get_quote(self, lines):
            raise NotImplementedError

    with pytest.raises(TypeError):
        Incomplete()


def test_adapter_errors_share_a_base_class() -> None:
    assert issubclass(ListingNotFound, AdapterError)
    assert issubclass(ListingUnavailable, AdapterError)


def test_discovery_finds_concrete_adapters_sorted_by_name(
    make_package: Callable[[dict[str, str]], str],
) -> None:
    package = make_package(
        {
            "beta": adapter_source("Beta", name="Beta"),
            "alpha": adapter_source("Alpha", name="Alpha"),
            "reexport": "from __PKG__.alpha import Alpha\n",
            "shared": (
                "from bestcart.adapters.base import PlatformAdapter\n\n\n"
                "class Shared(PlatformAdapter):\n    pass\n"
            ),
        }
    )
    adapters = discover_adapters(package)
    assert list(adapters) == ["Alpha", "Beta"]
    assert all(issubclass(cls, PlatformAdapter) for cls in adapters.values())


def test_infrastructure_modules_are_not_scanned(
    make_package: Callable[[dict[str, str]], str],
) -> None:
    package = make_package(
        {
            "alpha": adapter_source("Alpha", name="Alpha"),
            "fixture": adapter_source("Engine"),
        }
    )
    assert list(discover_adapters(package)) == ["Alpha"]


def test_adapter_without_a_name_is_rejected(
    make_package: Callable[[dict[str, str]], str],
) -> None:
    package = make_package({"nameless": adapter_source("Nameless")})
    with pytest.raises(TypeError, match="'name'"):
        discover_adapters(package)


def test_adapter_without_a_synthetic_flag_is_rejected(
    make_package: Callable[[dict[str, str]], str],
) -> None:
    source = adapter_source("Flagless", name="Flagless", synthetic=None)
    package = make_package({"flagless": source})
    with pytest.raises(TypeError, match="'synthetic'"):
        discover_adapters(package)


def test_two_adapters_with_the_same_name_are_rejected(
    make_package: Callable[[dict[str, str]], str],
) -> None:
    package = make_package(
        {
            "one": adapter_source("One", name="Same"),
            "two": adapter_source("Two", name="Same"),
        }
    )
    with pytest.raises(TypeError, match="Same"):
        discover_adapters(package)


def test_load_adapters_instantiates_each_adapter(
    make_package: Callable[[dict[str, str]], str],
) -> None:
    package = make_package({"alpha": adapter_source("Alpha", name="Alpha")})
    adapters = load_adapters(package)
    assert list(adapters) == ["Alpha"]
    assert isinstance(adapters["Alpha"], PlatformAdapter)
