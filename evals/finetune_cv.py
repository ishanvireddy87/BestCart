"""Calibrated 3-fold evaluation of the fine-tuned matchers, tracked in MLflow.

Protocol: for each held-out fold, train on one remaining fold, tune the threshold on the
other, test on the held-out fold, and do both assignments.
Run from the project root: python evals\finetune_cv.py
Needs the 'ml' and 'track' extras. Writes evals/results/finetune_cv.json.
"""

import json
from collections.abc import Sequence
from pathlib import Path

import mlflow

from bestcart.matching.baseline import SCORERS, Scorer
from bestcart.matching.calibrated import Fit, MethodResult, calibrated_cv, fixed
from bestcart.matching.compare import with_rules
from bestcart.matching.embed import (
    MODEL_NAME,
    EmbeddingScorer,
    SentenceTransformerEmbedder,
    listing_text,
)
from bestcart.matching.folds import build_folds, load_folds
from bestcart.matching.pairs import Pair, load_catalog, load_products
from bestcart.matching.train import MiniLMEncoder, TorchEmbedder, TrainConfig, train

KEYS = ("precision", "recall", "f1", "roc_auc", "average_precision")
LOSSES = ("contrastive", "triplet")
RESULTS = Path(__file__).resolve().parent / "results" / "finetune_cv.json"


def summarize(result: MethodResult) -> dict[str, float]:
    row = {f"macro_{key}": result.macro(key) for key in KEYS}
    for fold in sorted({e.test_fold for e in result.evaluations}):
        row.update({f"{key}_fold{fold}": result.fold_mean(fold, key) for key in KEYS})
    return row


def main() -> None:
    catalog = load_catalog()
    folds = build_folds(load_folds(), load_products(), catalog)
    texts = [listing_text(item.name, item.size_label) for item in catalog.values()]

    pretrained = EmbeddingScorer(SentenceTransformerEmbedder())
    pretrained.warm(texts)
    methods: dict[str, Fit] = {
        "string_only": fixed(SCORERS["string_only"]),
        "string_plus_rules": fixed(SCORERS["string_plus_rules"]),
        "minilm": fixed(pretrained),
        "minilm_plus_rules": fixed(with_rules(pretrained)),
    }

    trained: dict[tuple[str, int], EmbeddingScorer] = {}
    curves: dict[tuple[str, int], list[float]] = {}

    def finetuner(loss: str) -> Fit:
        def fit(train_fold: int, pairs: Sequence[Pair]) -> Scorer:
            if (loss, train_fold) not in trained:
                encoder = MiniLMEncoder()
                curves[loss, train_fold] = train(encoder, pairs, TrainConfig(loss=loss))
                scorer = EmbeddingScorer(TorchEmbedder(encoder))
                scorer.warm(texts)
                trained[loss, train_fold] = scorer
            return trained[loss, train_fold]

        return fit

    for loss in LOSSES:
        base = finetuner(loss)
        methods[f"finetuned_{loss}"] = base

        def with_rules_fit(train_fold: int, pairs: Sequence[Pair], base: Fit = base) -> Scorer:
            return with_rules(base(train_fold, pairs))

        methods[f"finetuned_{loss}_plus_rules"] = with_rules_fit

    results = calibrated_cv(folds, methods)
    summaries = {result.method: summarize(result) for result in results}

    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    mlflow.set_experiment("bestcart-matching")
    for loss in LOSSES:
        with mlflow.start_run(run_name=f"calibrated-3fold-{loss}"):
            config = TrainConfig(loss=loss)
            mlflow.log_params(
                {
                    "protocol": "train on one fold, calibrate on another, test on the third",
                    "model": MODEL_NAME,
                    **config.model_dump(),
                }
            )
            for (kind, index), losses in curves.items():
                if kind == loss:
                    for epoch, value in enumerate(losses, start=1):
                        mlflow.log_metric(f"train_loss_fold{index}", value, step=epoch)
            for name in (f"finetuned_{loss}", f"finetuned_{loss}_plus_rules"):
                suffix = name.removeprefix(f"finetuned_{loss}")
                mlflow.log_metrics({f"{key}{suffix}": v for key, v in summaries[name].items()})

    print("TRAINING LOSS PER EPOCH (model trained on that fold)")
    for (loss, index), values in sorted(curves.items()):
        print(f"  {loss} fold {index}: " + " -> ".join(f"{value:.4f}" for value in values))

    print("\nMACRO AVERAGE OVER THE 3 HELD-OUT FOLDS")
    print("| matcher | precision | recall | F1 | ROC-AUC | AP |")
    print("|---|---|---|---|---|---|")
    for name, row in summaries.items():
        print(
            f"| {name} | {row['macro_precision']:.3f} | {row['macro_recall']:.3f} | "
            f"{row['macro_f1']:.3f} | {row['macro_roc_auc']:.3f} | "
            f"{row['macro_average_precision']:.3f} |"
        )

    print("\nPER HELD-OUT FOLD (mean of the two models that never saw it)")
    print("| matcher | held-out families | precision | recall | F1 | ROC-AUC | AP |")
    print("|---|---|---|---|---|---|---|")
    for result in results:
        for fold in folds:
            m = {key: result.fold_mean(fold.index, key) for key in KEYS}
            print(
                f"| {result.method} | {'+'.join(fold.families)} | {m['precision']:.3f} | "
                f"{m['recall']:.3f} | {m['f1']:.3f} | {m['roc_auc']:.3f} | "
                f"{m['average_precision']:.3f} |"
            )

    payload = {
        "protocol": "train on one fold, calibrate on another, test on the third; both ways",
        "curves": {f"{loss}_train_fold{i}": v for (loss, i), v in sorted(curves.items())},
        "summary": {
            name: {key: round(value, 4) for key, value in row.items()}
            for name, row in summaries.items()
        },
    }
    RESULTS.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nsaved {RESULTS}")


if __name__ == "__main__":
    main()
