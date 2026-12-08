r"""Field-level accuracy of the rule-based offer extractor, on the corpus and stress variants.

SYNTHETIC text written by the same author as the extractor: high scores on the original text
show robustness to my phrasings, not to real offer text. Writes
evals/results/offers_extraction.json. Run: python evals\offers_extraction.py
"""

import json
from pathlib import Path

from bestcart.offers.corpus import load_corpus
from bestcart.offers.extract import extract_offer
from bestcart.offers.extract_eval import FIELDS, PERTURBATIONS, diff_fields, evaluate_extractor

RESULTS = Path(__file__).resolve().parent / "results" / "offers_extraction.json"


def main() -> None:
    docs = load_corpus()
    results: dict[str, object] = {
        "note": "SYNTHETIC corpus; extractor and generator share an author",
        "documents": len(docs),
    }
    print(f"{'variant':<16}{'exact':>8}{'failures':>10}   worst fields")
    for name, perturb in PERTURBATIONS.items():
        report = evaluate_extractor(docs, extract_offer, perturb)
        results[name] = report.model_dump()
        worst = sorted(FIELDS, key=lambda field: report.per_field[field])[:3]
        shown = ", ".join(f"{f} {report.per_field[f]:.3f}" for f in worst)
        print(f"{name:<16}{report.exact_match:>8.3f}{report.failures:>10}   {shown}")
        if report.exact_match < 1.0:
            shown_examples = 0
            for doc in docs:
                try:
                    wrong = diff_fields(extract_offer(perturb(doc.text)), doc.offer)
                except ValueError:
                    wrong = ["(raised)"]
                if wrong and shown_examples < 3:
                    shown_examples += 1
                    print(f"    wrong {wrong}: {perturb(doc.text)[:140]}")
    RESULTS.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
