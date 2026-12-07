"""First real fine-tuning run: fold 0 held out, every run tracked in MLflow.

Run from the project root: python evals\finetune_fold0.py
View the runs:             mlflow ui --backend-store-uri sqlite:///mlflow.db
Needs the 'ml' and 'track' extras. Writes evals/results/finetune_fold0.json.
"""

import json
from pathlib import Path

import mlflow

from bestcart.matching.baseline import SCORERS, Scorer, evaluate, tune_threshold
from bestcart.matching.compare import with_rules
from bestcart.matching.embed import (
    MODEL_NAME,
    EmbeddingScorer,
    SentenceTransformerEmbedder,
    listing_text,
)
from bestcart.matching.folds import Fold, build_folds, load_folds
from bestcart.matching.pairs import load_catalog, load_products
from bestcart.matching.ranking import average_precision, roc_auc
from bestcart.matching.train import MiniLMEncoder, TorchEmbedder, TrainConfig, train

FOLD = 0
RESULTS = Path(__file__).resolve().parent / "results" / "finetune_fold0.json"


def measure(fold: Fold, scorer: Scorer) -> dict[str, float]:
    """Tune the threshold on the fold's train pairs, then score its held-out test pairs."""
    threshold = tune_threshold(fold.train, scorer)
    metrics = evaluate(fold.test, scorer, threshold)
    return {
        "threshold": threshold,
        "precision": metrics.precision,
        "recall": metrics.recall,
        "f1": metrics.f1,
        "roc_auc": roc_auc(fold.test, scorer),
        "average_precision": average_precision(fold.test, scorer),
    }


def main() -> None:
    catalog = load_catalog()
    fold = build_folds(load_folds(), load_products(), catalog)[FOLD]
    texts = [listing_text(item.name, item.size_label) for item in catalog.values()]
    held_out = "+".join(fold.families)
    print(f"fold {FOLD} holds out {held_out}: {len(fold.train)} train, {len(fold.test)} test pairs")

    pretrained = EmbeddingScorer(SentenceTransformerEmbedder())
    pretrained.warm(texts)
    before = {**SCORERS, "minilm": pretrained, "minilm_plus_rules": with_rules(pretrained)}
    rows = {name: measure(fold, scorer) for name, scorer in before.items()}

    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    mlflow.set_experiment("bestcart-matching")
    curves: dict[str, list[float]] = {}
    for loss in ("contrastive", "triplet"):
        config = TrainConfig(loss=loss)
        with mlflow.start_run(run_name=f"fold{FOLD}-{loss}"):
            mlflow.log_params(
                {
                    "fold": FOLD,
                    "held_out": held_out,
                    "model": MODEL_NAME,
                    "train_pairs": len(fold.train),
                    "test_pairs": len(fold.test),
                    **config.model_dump(),
                }
            )
            encoder = MiniLMEncoder()
            losses = train(encoder, fold.train, config)
            for epoch, value in enumerate(losses, start=1):
                mlflow.log_metric("train_loss", value, step=epoch)

            tuned = EmbeddingScorer(TorchEmbedder(encoder))
            tuned.warm(texts)
            run_rows = {
                f"finetuned_{loss}": measure(fold, tuned),
                f"finetuned_{loss}_plus_rules": measure(fold, with_rules(tuned)),
            }
            for name, row in run_rows.items():
                suffix = name.removeprefix(f"finetuned_{loss}")
                mlflow.log_metrics({f"test_{key}{suffix}": value for key, value in row.items()})
            mlflow.log_dict({"fold": FOLD, "rows": run_rows, "losses": losses}, "fold_result.json")
            rows.update(run_rows)
            curves[loss] = losses

    print("\nTRAINING LOSS PER EPOCH")
    for loss, losses in curves.items():
        print(f"  {loss}: " + " -> ".join(f"{value:.4f}" for value in losses))

    print(f"\nFOLD {FOLD} TEST PAIRS (threshold tuned on the fold's train pairs)")
    print("| matcher | threshold | precision | recall | F1 | ROC-AUC | AP |")
    print("|---|---|---|---|---|---|---|")
    for name, row in rows.items():
        print(
            f"| {name} | {row['threshold']:.3f} | {row['precision']:.3f} | {row['recall']:.3f} | "
            f"{row['f1']:.3f} | {row['roc_auc']:.3f} | {row['average_precision']:.3f} |"
        )

    payload = {
        "fold": FOLD,
        "held_out": held_out,
        "losses": curves,
        "rows": {name: {k: round(v, 4) for k, v in row.items()} for name, row in rows.items()},
    }
    RESULTS.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nsaved {RESULTS}")


if __name__ == "__main__":
    main()
