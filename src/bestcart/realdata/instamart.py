"""Instamart adapter over Swiggy's official MCP server. Real data, never synthetic.

Built from Swiggy's published schemas only; no live call has been made yet. It lives outside
bestcart.adapters because that package is auto-discovered and every class in it is created
with no arguments.

Quoting replaces the signed-in account's real Instamart cart (update_cart) and reads the bill
back (get_cart). It never calls checkout or any payment tool, and refuses to touch the cart
unless allow_cart_writes is set. The quote reflects the signed-in account (its card, membership
and first-order status), not the Cart given to the pricing engine, so it carries no offers.
"""

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any, ClassVar, Protocol

from pydantic import ValidationError

from bestcart.adapters import AdapterError, ListingNotFound, ListingUnavailable, PlatformAdapter
from bestcart.config import ConfigError
from bestcart.models import Fee, FeeKind, Item, Listing, Offer, OrderLine, PlatformQuote

INSTAMART_URL = "https://mcp.swiggy.com/im"
UNIT_VAR = "BESTCART_INSTAMART_PRICE_UNIT"
ADDRESS_VAR = "BESTCART_INSTAMART_ADDRESS_ID"
WRITES_VAR = "BESTCART_INSTAMART_ALLOW_CART_WRITES"

_RUPEE_MARK = re.compile("\u20b9|\\brs\\b\\.?", re.IGNORECASE)
_BILL_SHAPE = "billBreakdown is not in the expected shape"

# Bill labels that restate the item total; the reconciliation check catches a wrong skip.
_SKIP_LABELS = ("item total", "items total", "subtotal", "sub total", "cart total")
_NOT_A_FEE = re.compile(r"\btip\b|donat")
# First match wins, so tax words come before the fee they may mention ("GST on delivery").
# Handling fee -> PLATFORM is a judgement call; check it against a real bill.
_FEE_WORDS: tuple[tuple[str, FeeKind], ...] = (
    ("gst", FeeKind.TAX),
    ("tax", FeeKind.TAX),
    ("delivery", FeeKind.DELIVERY),
    ("handling", FeeKind.PLATFORM),
    ("platform", FeeKind.PLATFORM),
    ("packaging", FeeKind.PACKAGING),
    ("packing", FeeKind.PACKAGING),
    ("surge", FeeKind.SURGE),
    ("rain", FeeKind.SURGE),
)


class InstamartError(AdapterError):
    """Instamart answered in a way we cannot use."""


class BillParseError(InstamartError):
    """A bill line could not be mapped to a fee."""


class QuoteMismatch(InstamartError):
    """The cart or its total does not match what was asked for."""


class CartWriteNotAllowed(InstamartError):
    """Quoting would overwrite the account's real cart and writes are not enabled."""


class PriceUnit(StrEnum):
    """What a bare number from Swiggy means. Swiggy's docs do not say, so it is required."""

    RUPEES = "rupees"
    PAISE = "paise"


@dataclass(frozen=True)
class InstamartSettings:
    price_unit: PriceUnit
    address_id: str
    allow_cart_writes: bool = False

    def __post_init__(self) -> None:
        if not self.address_id.strip():
            raise ConfigError(f"Instamart address_id must not be blank (set {ADDRESS_VAR})")


def _flag(var: str, raw: str) -> bool:
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"", "0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{var} must be true or false, got {raw!r}")


def settings_from_env(env: Mapping[str, str] | None = None) -> InstamartSettings:
    """Read settings from `env` (default: os.environ). Unit and address are required."""
    source = os.environ if env is None else env
    raw_unit = source.get(UNIT_VAR, "").strip().lower()
    try:
        unit = PriceUnit(raw_unit)
    except ValueError as exc:
        raise ConfigError(f"{UNIT_VAR} must be 'rupees' or 'paise', got {raw_unit!r}") from exc
    return InstamartSettings(
        unit,
        source.get(ADDRESS_VAR, ""),
        _flag(WRITES_VAR, source.get(WRITES_VAR, "")),
    )


def to_paise(value: object, unit: PriceUnit) -> int:
    """Convert a price from Swiggy to integer paise, or raise.

    Strings with a rupee sign or "Rs" are rupees whatever `unit` says; "FREE" is zero;
    a minus sign or leading bracket makes the value negative.
    """
    if isinstance(value, bool):
        raise InstamartError(f"not a price: {value!r}")
    if isinstance(value, int | float):
        amount, rupees = Decimal(str(value)), unit is PriceUnit.RUPEES
    elif isinstance(value, str):
        text = value.strip()
        if text.casefold() == "free":
            return 0
        rupees = unit is PriceUnit.RUPEES or bool(_RUPEE_MARK.search(text))
        try:
            amount = Decimal(re.sub(r"[^0-9.]", "", _RUPEE_MARK.sub("", text)))
        except InvalidOperation as exc:
            raise InstamartError(f"not a price: {value!r}") from exc
        if "-" in text or "\u2212" in text or text.startswith("("):
            amount = -amount
    else:
        raise InstamartError(f"not a price: {value!r}")
    paise = amount * 100 if rupees else amount
    if not paise.is_finite() or paise != paise.to_integral_value():
        raise InstamartError(f"price {value!r} is not a whole number of paise")
    return int(paise)


def _data(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    """Unwrap Swiggy's {success, data} envelope if present; raise on a reported failure."""
    if payload.get("success") is False:
        error = payload.get("error")
        detail = error.get("message") if isinstance(error, dict) else None
        raise InstamartError(f"Instamart reported a failure: {detail or 'no detail'}")
    inner = payload.get("data")
    return inner if isinstance(inner, dict) else payload


def _text(obj: Mapping[str, Any], key: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value:
        raise InstamartError(f"missing or invalid {key!r}")
    return value


def _names(items: object) -> str:
    return ", ".join(str(i.get("itemName", "?")) for i in items if isinstance(i, dict))  # type: ignore[attr-defined]


class ToolCaller(Protocol):
    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]: ...


@dataclass(frozen=True)
class _Sku:
    spin_id: str
    sku_id: str
    name: str
    available: bool


def _listings_from(product: object, unit: PriceUnit) -> list[tuple[Listing, _Sku]]:
    if not isinstance(product, dict):
        raise InstamartError("product is not an object")
    variations = product.get("variations")
    if not isinstance(variations, list):
        raise InstamartError("product has no variations list")
    found = []
    for variation in variations:
        if not isinstance(variation, dict):
            raise InstamartError("variation is not an object")
        spin, sku = _text(variation, "spinId"), _text(variation, "skuId")
        price = variation.get("price")
        if not isinstance(price, dict):
            raise InstamartError("variation has no price object")
        available = variation.get("isInStockAndAvailable")
        if not isinstance(available, bool):
            raise InstamartError("isInStockAndAvailable must be true or false")
        name = variation.get("displayName") or product.get("displayName")
        size = variation.get("quantityDescription")
        try:
            listing = Listing(
                platform=InstamartAdapter.name,
                listing_id=spin,
                name=name,
                size_label=size if isinstance(size, str) and size else None,
                unit_price_paise=to_paise(price.get("offerPrice"), unit),
                available=available,
                synthetic=False,
            )
        except ValidationError as exc:
            raise InstamartError(f"search result is not a valid listing: {exc}") from exc
        found.append((listing, _Sku(spin, sku, listing.name, available)))
    return found


def _fee_kind(lowered: str, label: str) -> FeeKind:
    if _NOT_A_FEE.search(lowered):
        raise BillParseError(f"bill line {label!r} (tip or donation) cannot be priced")
    for word, kind in _FEE_WORDS:
        if re.search(rf"\b{word}", lowered):
            return kind
    raise BillParseError(f"unrecognised bill line {label!r}; add it to _FEE_WORDS or skip it")


def _read_bill(cart: Mapping[str, Any], unit: PriceUnit) -> tuple[tuple[Fee, ...], int]:
    bill = cart.get("billBreakdown")
    lines = bill.get("lineItems") if isinstance(bill, dict) else None
    to_pay = bill.get("toPay") if isinstance(bill, dict) else None
    if not isinstance(lines, list) or not isinstance(to_pay, dict):
        raise BillParseError(_BILL_SHAPE)
    fees = []
    for line in lines:
        label = line.get("label") if isinstance(line, dict) else None
        if not isinstance(label, str):
            raise BillParseError(_BILL_SHAPE)
        lowered = label.strip().casefold()
        if any(phrase in lowered for phrase in _SKIP_LABELS):
            continue
        kind = _fee_kind(lowered, label)
        amount = to_paise(line.get("value"), unit)
        if amount < 0:
            raise BillParseError(f"bill line {label!r} is negative; a discount is not a fee")
        fees.append(Fee(kind=kind, amount_paise=amount))
    return tuple(fees), to_paise(to_pay.get("value"), unit)


class InstamartAdapter(PlatformAdapter):
    name: ClassVar[str] = "Instamart"
    synthetic: ClassVar[bool] = False

    def __init__(self, client: ToolCaller, settings: InstamartSettings) -> None:
        self._client = client
        self._settings = settings
        self._skus: dict[str, _Sku] = {}

    def search(self, query: str, limit: int = 10) -> list[Listing]:
        """Search Instamart at the configured address. A blank query raises: Swiggy needs text."""
        if limit < 1:
            raise ValueError("limit must be at least 1")
        text = query.strip()
        if not text:
            raise ValueError("Instamart search needs a non-empty query")
        payload = self._client.call_tool(
            "search_products", {"query": text, "addressId": self._settings.address_id}
        )
        products = _data(payload).get("products")
        if not isinstance(products, list):
            raise InstamartError("search response has no products list")
        found: dict[str, tuple[Listing, _Sku]] = {}
        for product in products:
            for listing, sku in _listings_from(product, self._settings.price_unit):
                found.setdefault(listing.listing_id, (listing, sku))
        chosen = list(found.values())[:limit]
        for listing, sku in chosen:
            self._skus[listing.listing_id] = sku
        return [listing for listing, _ in chosen]

    def get_quote(self, lines: Sequence[OrderLine]) -> PlatformQuote:
        """Price the lines by replacing the account's real cart. Needs allow_cart_writes."""
        if not lines:
            raise ValueError("an order needs at least one line")
        if not self._settings.allow_cart_writes:
            raise CartWriteNotAllowed(
                f"quoting replaces your real Instamart cart; set {WRITES_VAR}=true to allow it"
            )
        wanted: dict[str, int] = {}
        for line in lines:
            sku = self._skus.get(line.listing_id)
            if sku is None:
                raise ListingNotFound(
                    f"{self.name} has no listing {line.listing_id!r}; search first"
                )
            if not sku.available:
                raise ListingUnavailable(f"{sku.name!r} is not available on {self.name}")
            wanted[line.listing_id] = wanted.get(line.listing_id, 0) + line.quantity
        items = [
            {"spinId": spin, "skuId": self._skus[spin].sku_id, "quantity": quantity}
            for spin, quantity in wanted.items()
        ]
        update = _data(
            self._client.call_tool(
                "update_cart", {"items": items, "selectedAddressId": self._settings.address_id}
            )
        )
        if update.get("removedOutOfStockItems"):
            removed = _names(update["removedOutOfStockItems"])
            raise ListingUnavailable(f"Instamart removed: {removed}")
        if update.get("reducedQuantityItems"):
            capped = _names(update["reducedQuantityItems"])
            raise ListingUnavailable(f"Instamart capped: {capped}")
        cart = _data(self._client.call_tool("get_cart", {}))
        return self._quote_from_cart(cart, wanted)

    def get_offers(self) -> list[Offer]:
        """No offers: the docs list a coupons tool but say it is not rolled out to everyone."""
        return []

    def _quote_from_cart(self, cart: Mapping[str, Any], wanted: dict[str, int]) -> PlatformQuote:
        unit = self._settings.price_unit
        if cart.get("cartAbsent"):
            reason = cart.get("cartAbsentReason") or "no reason given"
            raise InstamartError(f"Instamart reports no cart: {reason}")
        if cart.get("unserviceableItems"):
            names = _names(cart["unserviceableItems"])
            raise ListingUnavailable(f"Instamart cannot deliver to this address: {names}")
        raw_items = cart.get("items")
        if not isinstance(raw_items, list) or not raw_items:
            raise InstamartError("cart has no items")
        items: list[Item] = []
        got: dict[str, int] = {}
        for raw in raw_items:
            if not isinstance(raw, dict):
                raise InstamartError("cart item is not an object")
            spin = _text(raw, "spinId")
            quantity = raw.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
                raise InstamartError(f"cart item {spin!r} has an invalid quantity")
            variant = raw.get("itemVariant")
            try:
                item = Item(
                    name=_text(raw, "itemName"),
                    size_label=variant if isinstance(variant, str) and variant else None,
                    unit_price_paise=to_paise(raw.get("discountedFinalPrice"), unit),
                    quantity=quantity,
                )
            except ValidationError as exc:
                raise InstamartError(f"cart item {spin!r} is not valid: {exc}") from exc
            items.append(item)
            got[spin] = got.get(spin, 0) + quantity
        if got != wanted:
            raise QuoteMismatch(f"cart has {got}, but {wanted} was requested")
        fees, to_pay = _read_bill(cart, unit)
        total = sum(i.line_total_paise for i in items) + sum(f.amount_paise for f in fees)
        if total != to_pay:
            raise QuoteMismatch(
                f"items plus fees are {total} paise but Instamart asks {to_pay} paise; "
                "a bill line or a price unit may be misread"
            )
        return PlatformQuote(
            platform=self.name, items=tuple(items), fees=fees, offers=(), synthetic=False
        )
