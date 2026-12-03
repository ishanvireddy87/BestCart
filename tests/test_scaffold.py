"""Step 0 scaffold checks: package imports, repo layout, and no committed secrets."""

import re
from pathlib import Path

import bestcart

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_PATHS = [
    "src/bestcart/__init__.py",
    "tests",
    "data",
    "docs",
    "evals",
    "pyproject.toml",
    ".env.example",
    ".pre-commit-config.yaml",
    ".github/workflows/ci.yml",
    "README.md",
]


def test_package_has_semver_version() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", bestcart.__version__)


def test_required_repo_paths_exist() -> None:
    missing = [p for p in REQUIRED_PATHS if not (ROOT / p).exists()]
    assert not missing, f"missing: {missing}"


def test_env_example_has_no_real_secrets() -> None:
    """Every secret-looking key in .env.example must have an empty value."""
    secret_key = re.compile(r"(KEY|SECRET|TOKEN|PASSWORD)", re.IGNORECASE)
    leaked = []
    for line in (ROOT / ".env.example").read_text().splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        if secret_key.search(name) and value.strip():
            leaked.append(name)
    assert not leaked, f"non-empty secret values in .env.example: {leaked}"


def test_real_env_file_is_gitignored() -> None:
    patterns = (ROOT / ".gitignore").read_text().splitlines()
    assert ".env" in patterns
    assert "!.env.example" in patterns
