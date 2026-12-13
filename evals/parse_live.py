"""Live parse evaluation: run the configured model over the labelled requests.

Run: python evals\\parse_live.py
Finished parses are cached in evals\results\\parse_cache.json (per model), so a run stopped by a
rate limit resumes where it left off. Delete that file for a fresh run. Environment:
BESTCART_EVAL_PAUSE (seconds between API calls, default 7), BESTCART_EVAL_WAIT (rate-limit
retry wait, default 30). Results go to evals\results\\parse_live.json.
"""

import json
import os
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

from bestcart.agent.llm import build_llm, claude_parser
from bestcart.agent.parse_eval import evaluate, load_cases
from bestcart.agent.state import ParsedRequest

PLATFORMS = ("swiggy", "zomato", "zepto", "instamart", "toing")
RESULTS_DIR = Path(__file__).resolve().parent / "results"
RESULTS = RESULTS_DIR / "parse_live.json"
CACHE = RESULTS_DIR / "parse_cache.json"
MAX_ERRORS_IN_A_ROW = 3


def pct(count: int, total: int) -> str:
    return f"{count:>3}/{total} ({100 * count / total:5.1f}%)"


def describe(lines, bank, first_order, memberships) -> str:
    items = [(line.name, line.quantity, line.size_label) for line in lines]
    return f"{items} bank={bank} first_order={first_order} memberships={sorted(memberships)}"


def read_cache() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def cached_parser(
    parser: Callable[[str], ParsedRequest], model: str, pause: float
) -> Callable[[str], ParsedRequest]:
    """Reuse saved parses for this model; pause between real calls; save each new parse."""
    everything = read_cache()
    entries = everything.setdefault(model, {})
    called = {"any": False}

    def parse(text: str) -> ParsedRequest:
        if text in entries:
            return ParsedRequest.model_validate(entries[text])
        if called["any"] and pause:
            time.sleep(pause)
        called["any"] = True
        parsed = parser(text)
        entries[text] = parsed.model_dump(mode="json")
        CACHE.write_text(
            json.dumps(everything, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return parsed

    return parse


def main() -> None:
    cases = load_cases()
    llm = build_llm()
    model = str(getattr(llm, "model", getattr(llm, "model_name", "?")))
    pause = float(os.environ.get("BESTCART_EVAL_PAUSE", "7"))
    wait = float(os.environ.get("BESTCART_EVAL_WAIT", "30"))
    saved = len(read_cache().get(model, {}))
    print(f"model: {model}; {len(cases)} requests; pause {pause}s; {saved} parses cached")
    parser = cached_parser(claude_parser(llm, PLATFORMS), model, pause)
    errors_in_a_row = {"count": 0}

    def progress(index: int, score) -> None:
        if score.error:
            errors_in_a_row["count"] += 1
            print(f"[{index + 1}/{len(cases)}] {score.case_id} ERROR {score.error[:160]}")
            if errors_in_a_row["count"] >= MAX_ERRORS_IN_A_ROW:
                raise SystemExit(
                    "stopping: errors in a row (likely a rate limit). "
                    "Finished parses are cached; rerun later to continue."
                )
        else:
            errors_in_a_row["count"] = 0
            mark = "ok" if score.exact else "miss"
            print(f"[{index + 1}/{len(cases)}] {score.case_id} {mark}", flush=True)

    report = evaluate(cases, parser, wait=wait, progress=progress)
    total = report.cases
    print()
    print("exact (all fields)  ", pct(report.exact, total))
    print("items               ", pct(report.lines, total))
    print("bank                ", pct(report.bank, total))
    print("first order         ", pct(report.first_order, total))
    print("memberships         ", pct(report.memberships, total))
    print("call errors         ", pct(report.errors, total))
    by_id = {case.id: case for case in cases}
    for failure in report.failures:
        case = by_id[failure.case_id]
        print(f"\n{failure.case_id}: {case.text}")
        print("  expected:", describe(case.lines, case.bank, case.first_order, case.memberships))
        if failure.parsed is None:
            print("  error   :", failure.error)
        else:
            got = failure.parsed
            print("  got     :", describe(got.lines, got.bank, got.is_first_order, got.memberships))
    RESULTS.write_text(
        json.dumps(
            {
                "model": model,
                "date": date.today().isoformat(),
                "report": report.model_dump(mode="json"),
                "note": "40 requests written by the project author; may span several runs of "
                "the same model via a cache; not a benchmark",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
