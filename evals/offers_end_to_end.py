r"""End to end on the synthetic corpus: text -> extracted offers -> landed cost vs ground truth.

Re-runs the extractor stress variants through the pricing engine. SYNTHETIC data written by
the same author as the extractor. Writes evals/results/offers_end_to_end.json.
Run: python evals\offers_end_to_end.py
"""

import json
from pathlib import Path

from bestcart.offers.corpus import load_corpus
from bestcart.offers.extract import extract_offer
from bestcart.offers.extract_eval import PERTURBATIONS
from bestcart.offers.pipeline import run_end_to_end
from bestcart.offers.queries import load_queries

RESULTS = Path(__file__).resolve().parent / "results" / "offers_end_to_end.json"


def main() -> None:
    docs = load_corpus()
    queries = load_queries()
    results: dict[str, object] = {"note": "SYNTHETIC; extractor and generator share an author"}
    print(f"{'variant':<16}{'matching':>12}{'dropped':>9}{'mean total':>12}{'mean saving':>13}")
    for name, perturb in PERTURBATIONS.items():

        def extractor(text: str, perturb=perturb):
            return extract_offer(perturb(text))

        report = run_end_to_end(docs, queries, extractor)
        results[name] = report.model_dump()
        print(
            f"{name:<16}{f'{report.matching}/{report.queries}':>12}{report.dropped_offers:>9}"
            f"{report.mean_total_paise / 100:>11.2f}R{report.mean_saving_paise / 100:>12.2f}R"
        )
    RESULTS.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
