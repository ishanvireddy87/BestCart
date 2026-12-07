"""Threshold-free ranking metrics: how well do scores separate matches from non-matches?"""

from collections.abc import Sequence

from bestcart.matching.baseline import Scorer
from bestcart.matching.pairs import Pair


def _split_scores(pairs: Sequence[Pair], scorer: Scorer) -> tuple[list[float], list[float]]:
    positives = [scorer(pair) for pair in pairs if pair.label == 1]
    negatives = [scorer(pair) for pair in pairs if pair.label == 0]
    if not positives or not negatives:
        raise ValueError("need at least one match and one non-match")
    return positives, negatives


def roc_auc(pairs: Sequence[Pair], scorer: Scorer) -> float:
    """P(a random match outscores a random non-match); ties count half. 0.5 is chance."""
    positives, negatives = _split_scores(pairs, scorer)
    wins = sum((p > n) + 0.5 * (p == n) for p in positives for n in negatives)
    return wins / (len(positives) * len(negatives))


def average_precision(pairs: Sequence[Pair], scorer: Scorer) -> float:
    """Area under the precision-recall curve, stepping at each distinct score."""
    positives, negatives = _split_scores(pairs, scorer)
    scored = sorted([(s, 1) for s in positives] + [(s, 0) for s in negatives], reverse=True)
    true_positives = seen = 0
    previous_recall = 0.0
    total = 0.0
    index = 0
    while index < len(scored):
        score = scored[index][0]
        group = [label for value, label in scored[index:] if value == score]
        true_positives += sum(group)
        seen += len(group)
        recall = true_positives / len(positives)
        total += (recall - previous_recall) * true_positives / seen
        previous_recall = recall
        index += len(group)
    return total
