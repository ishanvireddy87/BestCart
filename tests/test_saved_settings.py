"""Saved settings fill what a typed request leaves out. The request itself always wins."""

from datetime import date

from accounts_helpers import ICE, make_world, parser_for, sign_up
from agent_fakes import fake_adapter, listing
from bestcart.agent import graph as graph_module
from bestcart.agent.rank import cart_for_request, saved_settings_note
from bestcart.agent.state import BasketLine, ParsedRequest, SavedSettings
from bestcart.models import Cart

DAY = date(2026, 12, 9)
SAVED = SavedSettings(bank="hdfc", memberships=frozenset({"swiggy"}), first_order=True)
SETTINGS = {
    "display_name": "Asha",
    "theme": "system",
    "bank": "HDFC",
    "memberships": ["swiggy"],
    "first_order": True,
}
NOTE = "Used your saved settings: hdfc card, swiggy membership, first-order offers."
ONLY_FIRST_ORDER = "Used your saved settings: first-order offers."


def request(**over) -> ParsedRequest:
    return ParsedRequest(lines=(BasketLine(name=ICE),), **over)


def parser_with(**over):
    parsed = request(**over)
    return lambda text: parsed


def record_carts(monkeypatch) -> list[Cart]:
    carts: list[Cart] = []
    real = graph_module.cart_for_request

    def spy(parsed, as_of, saved=None):
        cart = real(parsed, as_of, saved)
        carts.append(cart)
        return cart

    monkeypatch.setattr(graph_module, "cart_for_request", spy)
    return carts


def signed_in(world) -> object:
    client = world.client()
    sign_up(client)
    assert client.put("/auth/settings", json=SETTINGS).status_code == 200
    return client


def test_without_saved_settings_the_cart_is_what_the_request_says() -> None:
    parsed = request(bank=" HDFC ", memberships=frozenset({"Zepto"}))
    cart = cart_for_request(parsed, DAY)
    expected = Cart(as_of=DAY, bank="hdfc", is_first_order=False, memberships=frozenset({"zepto"}))
    assert cart == expected


def test_saved_settings_fill_what_the_request_leaves_out() -> None:
    cart = cart_for_request(request(), DAY, SAVED)
    expected = Cart(as_of=DAY, bank="hdfc", is_first_order=True, memberships=frozenset({"swiggy"}))
    assert cart == expected


def test_what_the_request_says_wins_over_saved_settings() -> None:
    parsed = request(bank="ICICI", memberships=frozenset({"zepto"}))
    cart = cart_for_request(parsed, DAY, SAVED)
    assert cart.bank == "icici"
    assert cart.memberships == frozenset({"zepto"})
    assert cart.is_first_order is True  # a request cannot say "not my first order"


def test_the_note_names_only_the_saved_settings_that_were_used() -> None:
    stated = request(bank="ICICI", memberships=frozenset({"zepto"}))
    assert saved_settings_note(request(), SAVED) == NOTE
    assert saved_settings_note(stated, SAVED) == ONLY_FIRST_ORDER
    assert saved_settings_note(request(), None) is None
    assert saved_settings_note(request(), SavedSettings()) is None


def test_a_signed_in_comparison_uses_the_saved_settings(tmp_path, monkeypatch) -> None:
    carts = record_carts(monkeypatch)
    client = signed_in(make_world(tmp_path))
    body = client.post("/compare", json={"request_text": "ice cream"}).json()
    assert body["status"] == "done"
    assert NOTE in body["warnings"]
    expected = Cart(as_of=DAY, bank="hdfc", is_first_order=True, memberships=frozenset({"swiggy"}))
    assert carts == [expected]


def test_the_request_wins_over_saved_settings_through_the_api(tmp_path, monkeypatch) -> None:
    carts = record_carts(monkeypatch)
    parser = parser_with(bank="ICICI", memberships=frozenset({"zepto"}))
    client = signed_in(make_world(tmp_path, parser=parser))
    body = client.post("/compare", json={"request_text": "ice cream"}).json()
    assert ONLY_FIRST_ORDER in body["warnings"]
    assert carts[0].bank == "icici"
    assert carts[0].memberships == frozenset({"zepto"})


def test_a_guest_gets_no_saved_settings(tmp_path, monkeypatch) -> None:
    carts = record_carts(monkeypatch)
    client = make_world(tmp_path).client()
    body = client.post("/compare", json={"request_text": "ice cream"}).json()
    assert body["status"] == "done"
    assert not any("saved settings" in warning for warning in body["warnings"])
    assert carts[0].bank is None
    assert carts[0].memberships == frozenset()
    assert carts[0].is_first_order is False


def test_saved_settings_survive_a_clarification_question(tmp_path, monkeypatch) -> None:
    carts = record_carts(monkeypatch)
    adapters = {"A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000)}
    world = make_world(tmp_path, adapters=adapters, parser=parser_for("Amul Milk"))
    client = signed_in(world)
    first = client.post("/compare", json={"request_text": "amul milk"}).json()
    assert first["status"] == "needs_clarification"
    second = client.post(f"/compare/{first['thread_id']}/answer", json={"answer": ICE}).json()
    assert second["status"] == "done"
    assert NOTE in second["warnings"]
    assert carts[0].bank == "hdfc"
