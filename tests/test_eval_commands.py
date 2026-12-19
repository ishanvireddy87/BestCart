"""`make eval` and `tasks.ps1 eval` must run the same, real scripts, and CI must run them."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def make_scripts(target: str) -> list[str]:
    block = re.search(rf"^{target}:.*\n((?:\t.*\n)+)", read("Makefile"), re.MULTILINE)
    assert block, f"no recipe for {target}"
    return re.findall(r"python evals/(\w+)\.py", block.group(1))


def ps1_scripts() -> tuple[list[str], list[str]]:
    text = read("tasks.ps1")
    fast = re.search(r"\$scripts = @\((.*)\)", text)
    extra = re.findall(r'\$scripts \+= "(\w+)"', text)
    assert fast, "no script list in tasks.ps1"
    return re.findall(r'"(\w+)"', fast.group(1)), extra


def test_both_runners_list_the_same_scripts() -> None:
    fast, extra = ps1_scripts()
    assert fast == make_scripts("eval")
    assert extra == make_scripts("eval-full")


def test_every_listed_script_exists() -> None:
    fast, extra = ps1_scripts()
    for name in [*fast, *extra]:
        assert (ROOT / "evals" / f"{name}.py").is_file(), name


def test_the_makefile_uses_tabs_for_recipes() -> None:
    lines = read("Makefile").splitlines()
    assert any(line.startswith("\t") for line in lines)
    assert not any(line.startswith(" ") for line in lines)
    assert ".PHONY:" in lines[0]


def test_ci_runs_the_evaluations() -> None:
    assert "make eval" in read(".github/workflows/ci.yml")
