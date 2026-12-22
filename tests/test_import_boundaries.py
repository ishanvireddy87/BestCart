"""Dependencies point inward: the pricing core imports nothing from the layers around it.

Each unit (a top-level module or a package) may import only the units listed for it. A new
package must be added here on purpose, so a layering mistake fails a test, not a code review.
"""

import ast
from pathlib import Path

import bestcart

ROOT = Path(bestcart.__file__).parent

ALLOWED: dict[str, set[str]] = {
    "money": set(),
    "models": {"money"},
    "pricing": {"models", "money"},
    "config": set(),
    "tracing": set(),
    "accounts": set(),
    "catalog": {"models", "money"},
    "checkout": {"catalog", "models", "money", "pricing"},
    "adapters": {"models", "money"},
    "matching": {"models", "adapters"},
    "offers": {"models", "money", "pricing", "adapters"},
    "mcp_client": {"config"},
    "realdata": {"adapters", "config", "models", "mcp_client"},
    "agent": {"adapters", "matching", "models", "money", "offers", "pricing", "tracing"},
    "sources": {"adapters", "config", "realdata"},
    "api": {
        "accounts",
        "adapters",
        "catalog",
        "checkout",
        "agent",
        "config",
        "db",
        "matching",
        "models",
        "money",
        "pricing",
        "sources",
        "tracing",
    },
    "db": {"models", "money"},
    "mcp_server": {"api", "db"},
}


def imported_units(source: str) -> set[str]:
    """The bestcart units a piece of source code imports."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module:
            parts = node.module.split(".")
            if parts == ["bestcart"]:
                found.update(alias.name for alias in node.names)
            elif parts[0] == "bestcart" and len(parts) > 1:
                found.add(parts[1])
        elif isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] == "bestcart" and len(parts) > 1:
                    found.add(parts[1])
    return found


def violations(unit: str, imports: set[str]) -> set[str]:
    return imports - {unit} - ALLOWED[unit]


def test_imported_units_reads_each_import_form() -> None:
    assert imported_units("from bestcart.models import X") == {"models"}
    assert imported_units("from bestcart import models, pricing") == {"models", "pricing"}
    assert imported_units("import bestcart.agent.graph") == {"agent"}
    assert imported_units("import os\nfrom pathlib import Path") == set()


def test_the_rule_can_fail() -> None:
    assert violations("models", {"agent"}) == {"agent"}
    assert violations("models", {"money", "models"}) == set()


def test_every_module_respects_the_layers() -> None:
    problems = []
    for path in sorted(ROOT.rglob("*.py")):
        relative = path.relative_to(ROOT)
        unit = relative.parts[0] if len(relative.parts) > 1 else relative.stem
        if unit not in ALLOWED:
            continue
        bad = violations(unit, imported_units(path.read_text(encoding="utf-8")))
        if bad:
            problems.append(f"{relative} imports {sorted(bad)}")
    assert problems == []
