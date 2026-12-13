"""Whole-run agent evaluation: complete runs checked against the pricing engine.

Needs no model and no API quota. All data is synthetic fixtures made for the scenarios.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from agent_scenarios import SCENARIOS  # noqa: E402

RESULTS = ROOT / "evals" / "results" / "agent_runs.json"


def main() -> None:
    outcomes: dict[str, str] = {}
    for name, scenario in SCENARIOS.items():
        try:
            scenario()
            outcomes[name] = "pass"
        except AssertionError as exc:
            outcomes[name] = f"FAIL {exc}"
        print(f"{name:<28}{outcomes[name]}")
    passed = sum(1 for value in outcomes.values() if value == "pass")
    print(f"\n{passed}/{len(outcomes)} whole-run scenarios agree with the pricing engine")
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "passed": passed,
        "scenarios": len(outcomes),
        "outcomes": outcomes,
        "note": "SYNTHETIC fixtures; scripted parser; no model involved",
    }
    RESULTS.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
