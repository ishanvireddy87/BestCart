"""Every platform result says whether its data is synthetic; unlabeled means synthetic."""

from datetime import date
from types import SimpleNamespace

from bestcart.agent.rank import price_platform
from bestcart.agent.state import BasketLine, LineMatch, PlatformResult
from bestcart.models import Cart


def test_a_result_is_synthetic_unless_it_says_otherwise() -> None:
    assert PlatformResult(platform="Alpha").synthetic is True


def test_the_label_comes_from_the_adapter() -> None:
    no_match = [
        LineMatch(
            line=BasketLine(name="Milk"), anchor_platform=None, listings={"Alpha": None}, scores={}
        )
    ]
    cart = Cart(as_of=date(2026, 12, 9))
    live = price_platform("Alpha", SimpleNamespace(synthetic=False), no_match, cart)
    fixture = price_platform("Alpha", SimpleNamespace(synthetic=True), no_match, cart)
    assert live.synthetic is False
    assert fixture.synthetic is True
    assert live.missing == ("Milk",)
