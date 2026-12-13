"""Cross-platform product matching for the agent: anchor on the best listing, then align."""

import re
from collections.abc import Mapping, Sequence

from bestcart.agent.state import BasketLine, LineMatch
from bestcart.matching.attributes import Attributes, extract_attributes
from bestcart.matching.embed import Embedder, cosine, listing_text
from bestcart.models import Listing

DEFAULT_MIN_SCORE = 0.5
DEFAULT_MIN_COVERAGE = 0.75  # share of the requested words a candidate's name must contain
ALIGN_MIN_OVERLAP = 0.5  # word overlap an equivalent listing needs with the anchor's name
DEFAULT_MARGIN = 0.05  # best option must beat a differently-worded runner-up by this much
_WORD = re.compile(r"[a-z]+")

Keyed = tuple[str, Listing]


def compatible(wanted: Attributes, candidate: Attributes, *, strict_brand: bool) -> bool:
    """Veto rules: a different brand, size or pack count is a different product.

    A candidate with no recognised brand passes unless strict_brand is set (used when the
    wanted attributes come from an anchor listing rather than from the shopper's words).
    """
    if wanted.brand is not None:
        if candidate.brand is None:
            if strict_brand:
                return False
        elif candidate.brand != wanted.brand:
            return False
    wanted_size = (wanted.quantity, wanted.unit)
    if wanted.quantity is not None and (candidate.quantity, candidate.unit) != wanted_size:
        return False
    return candidate.pack_count == wanted.pack_count


def words(text: str) -> frozenset[str]:
    """Lowercase letter-only words: apostrophes dropped, plural 's' removed, digits ignored."""
    cleaned = text.lower().replace("'", "").replace("\u2019", "")
    found = _WORD.findall(cleaned)
    return frozenset(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in found)


def coverage(wanted: str, candidate: str) -> float:
    """Share of the wanted words that appear in the candidate's name."""
    wanted_words = words(wanted)
    if not wanted_words:
        return 1.0
    return len(wanted_words & words(candidate)) / len(wanted_words)


def overlap(first: str, second: str) -> float:
    """Shared words as a share of the shorter name's words."""
    a, b = words(first), words(second)
    if not a or not b:
        return 1.0
    return len(a & b) / min(len(a), len(b))


def _attributes(listing: Listing) -> Attributes:
    return extract_attributes(listing.name, listing.size_label)


def _ranked(
    embedder: Embedder, text: str, items: Sequence[Keyed]
) -> list[tuple[str, Listing, float]]:
    """Items by cosine similarity to the text, best first; ties break by platform and id."""
    if not items:
        return []
    texts = [text, *(listing_text(item.name, item.size_label) for _, item in items)]
    vectors = embedder.embed(texts)
    scored = [
        (key, item, cosine(vectors[0], vector))
        for (key, item), vector in zip(items, vectors[1:], strict=True)
    ]
    return sorted(scored, key=lambda row: (-row[2], row[0], row[1].listing_id))


def _ambiguous(
    anchor: Listing, ranked: Sequence[tuple[str, Listing, float]], margin: float
) -> bool:
    """True if the top two options are near-tied and differ in extra words."""
    if len(ranked) < 2:
        return False
    (_, first, first_score), (_, second, second_score) = ranked[0], ranked[1]
    if first_score - second_score >= margin:
        return False
    base = words(anchor.name)
    return words(first.name) - base != words(second.name) - base


def match_line(
    line: BasketLine,
    candidates: Mapping[str, Sequence[Listing]],
    embedder: Embedder,
    min_score: float = DEFAULT_MIN_SCORE,
    min_coverage: float = DEFAULT_MIN_COVERAGE,
    margin: float = DEFAULT_MARGIN,
) -> LineMatch:
    """Find the anchor listing for a line, then the equivalent listing on each platform."""
    platforms = sorted(candidates)
    wanted = extract_attributes(line.name, line.size_label)
    pool = [
        (platform, listing)
        for platform in platforms
        for listing in candidates[platform]
        if listing.available
        and coverage(line.name, listing.name) >= min_coverage
        and compatible(wanted, _attributes(listing), strict_brand=False)
    ]
    ranked = _ranked(embedder, listing_text(line.name, line.size_label), pool)
    if not ranked or ranked[0][2] < min_score:
        return LineMatch(line=line, listings=dict.fromkeys(platforms))
    anchor_platform, anchor, anchor_score = ranked[0]
    anchor_attrs = _attributes(anchor)
    anchor_text = listing_text(anchor.name, anchor.size_label)
    listings: dict[str, Listing | None] = {anchor_platform: anchor}
    scores = {anchor_platform: anchor_score}
    ambiguous: list[str] = []
    for platform in platforms:
        if platform == anchor_platform:
            continue
        options = [
            (platform, listing)
            for listing in candidates[platform]
            if listing.available
            and overlap(anchor.name, listing.name) >= ALIGN_MIN_OVERLAP
            and compatible(anchor_attrs, _attributes(listing), strict_brand=True)
        ]
        best = _ranked(embedder, anchor_text, options)
        listings[platform] = None
        if best and best[0][2] >= min_score:
            if _ambiguous(anchor, best, margin):
                ambiguous.append(platform)
            else:
                listings[platform] = best[0][1]
                scores[platform] = best[0][2]
    return LineMatch(
        line=line,
        anchor_platform=anchor_platform,
        listings={platform: listings[platform] for platform in platforms},
        scores=scores,
        ambiguous=tuple(ambiguous),
    )
