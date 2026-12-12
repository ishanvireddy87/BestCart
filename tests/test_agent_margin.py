"""The best-candidate-with-margin rule: near-tied different variants are left unmatched."""

from agent_fakes import listing
from bestcart.agent.match import match_line
from bestcart.agent.state import BasketLine

LINE = BasketLine(name="Amul Vanilla Ice Cream")


class VariantEmbedder:
    """Scripted vectors: anything mentioning chocolate gets `chocolate`, the rest [1, 0]."""

    def __init__(self, chocolate: list[float]) -> None:
        self.chocolate = chocolate

    def embed(self, texts):
        return [self.chocolate if "chocolate" in t.casefold() else [1.0, 0.0] for t in texts]


def pool(zepto: list):
    return {
        "Swiggy": [listing("Swiggy", "sw-1", "Amul Vanilla Ice Cream Tub", "1 L")],
        "Zepto": zepto,
    }


VANILLA = listing("Zepto", "zp-1", "Amul Vanilla Ice Cream Tub", "1 L")
CHOCOLATE = listing("Zepto", "zp-2", "Amul Chocolate Ice Cream Tub", "1 L")


def test_a_near_tied_different_variant_leaves_the_platform_unmatched() -> None:
    near = VariantEmbedder([0.99, 0.14])
    match = match_line(LINE, pool([CHOCOLATE, VANILLA]), near, min_score=0.3)
    assert match.anchor_platform == "Swiggy"
    assert match.listings["Zepto"] is None


def test_with_the_margin_off_the_top_option_is_taken() -> None:
    near = VariantEmbedder([0.99, 0.14])
    match = match_line(LINE, pool([CHOCOLATE, VANILLA]), near, min_score=0.3, margin=0.0)
    assert match.listings["Zepto"].listing_id == "zp-1"


def test_a_clearly_worse_variant_does_not_block_the_match() -> None:
    far = VariantEmbedder([0.8, 0.6])
    match = match_line(LINE, pool([CHOCOLATE, VANILLA]), far, min_score=0.3)
    assert match.listings["Zepto"].listing_id == "zp-1"


def test_duplicate_listings_of_one_product_are_not_ambiguous() -> None:
    twin = listing("Zepto", "zp-3", "Amul Vanilla Ice Cream Tub", "1 L")
    match = match_line(LINE, pool([VANILLA, twin]), VariantEmbedder([0.0, 1.0]), min_score=0.3)
    assert match.listings["Zepto"].listing_id == "zp-1"
