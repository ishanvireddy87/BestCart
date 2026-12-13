"""A string similarity that compares sizes by value, so "1000 ml" and "1 L" agree.

The plain string score splits sizes into separate tokens, so equal sizes written differently
look different. Here the size becomes one canonical token and the loose size words are dropped.
"""

from bestcart.matching.attributes import extract_attributes
from bestcart.matching.baseline import jaccard, tokens
from bestcart.matching.pairs import Pair

_UNIT_WORDS = frozenset(
    {"ml", "l", "ltr", "litre", "liter", "g", "gm", "gms", "gram", "grams", "kg", "kgs"}
)


def normalised_tokens(name: str, size: str | None) -> frozenset[str]:
    """Name words plus one canonical size token (for example "1000ml") when a size is known."""
    attrs = extract_attributes(name, size)
    words = tokens(name)
    if attrs.quantity is None or attrs.unit is None:
        return words | tokens(size or "")
    kept = {word for word in words if not (word.isdigit() or word in _UNIT_WORDS)}
    kept.add(f"{attrs.quantity}{attrs.unit}")
    if attrs.pack_count > 1:
        kept.add(f"x{attrs.pack_count}")
    return frozenset(kept)


def string_size_score(pair: Pair) -> float:
    left = normalised_tokens(pair.left_name, pair.left_size)
    right = normalised_tokens(pair.right_name, pair.right_size)
    return jaccard(left, right)
