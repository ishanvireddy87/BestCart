"""The saved list routes and the checkout check. Every route needs a signed-in person."""

from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from bestcart.adapters.fixture import FIXTURE_DIR, FixtureError, load_fixture
from bestcart.api.auth import Auth
from bestcart.api.catalog import CatalogSource
from bestcart.api.list_schemas import (
    AddItemRequest,
    ChangeItemRequest,
    CheckoutOut,
    CheckoutSettingsOut,
    EstimateOut,
    ListItemOut,
    ListOut,
)
from bestcart.api.schemas import DiscountOut, FeeOut, SkippedOut
from bestcart.catalog.models import Catalog, CatalogListing, Product
from bestcart.catalog.queries import available_listings, find_product
from bestcart.checkout.estimate import Checkout, Estimate, ListEntry, PlatformTerms, check_list
from bestcart.db.lists import ListFull, ListStore, Target
from bestcart.db.records import ListItemRecord, UserRecord
from bestcart.models import Cart

NOT_SET_UP = "your list is not set up; run: alembic upgrade head"


def load_terms(directory: Path = FIXTURE_DIR) -> dict[str, PlatformTerms]:
    """Each platform's fee schedule and offers, from its fixture file. Bad files are skipped."""
    terms: dict[str, PlatformTerms] = {}
    for path in sorted(directory.glob("*.json")):
        try:
            data = load_fixture(path)
        except FixtureError:
            continue
        terms[data.platform] = PlatformTerms(fees=data.fees, offers=data.offers)
    return terms


class TermsSource:
    """Holds the fee schedules, loading the fixture files on first use."""

    def __init__(self, terms: Mapping[str, PlatformTerms] | None = None) -> None:
        self._terms = terms

    def get(self) -> Mapping[str, PlatformTerms]:
        if self._terms is None:
            self._terms = load_terms()
        return self._terms


def pick_listing(product: Product, platform: str) -> CatalogListing:
    """The product's listing on that app, if it can be ordered there today."""
    wanted = platform.strip().casefold()
    for found in available_listings(product):
        if found.platform.casefold() == wanted:
            return found
    detail = f"{product.name} is not available on {platform.strip()}"
    raise HTTPException(status_code=409, detail=detail)


def item_out(record: ListItemRecord, catalog: Catalog) -> ListItemOut:
    product = find_product(catalog, record.product_id)
    today = None
    if product is not None:
        today = next((item for item in product.listings if item.platform == record.platform), None)
    return ListItemOut(
        id=record.id,
        product_id=record.product_id,
        name=record.name,
        size_label=record.size_label,
        platform=record.platform,
        price_paise=record.price_paise,
        quantity=record.quantity,
        line_total_paise=record.price_paise * record.quantity,
        current_price_paise=None if today is None else today.price_paise,
        available=today is not None and today.available,
    )


def list_out(records: list[ListItemRecord], catalog: Catalog) -> ListOut:
    items = tuple(item_out(record, catalog) for record in records)
    return ListOut(
        synthetic=catalog.synthetic,
        items=items,
        count=sum(item.quantity for item in items),
        saved_total_paise=sum(item.line_total_paise for item in items),
    )


def estimate_out(estimate: Estimate, best_total: int | None) -> EstimateOut:
    breakdown = estimate.breakdown
    if breakdown is None:
        return EstimateOut(
            platform=estimate.platform,
            complete=False,
            missing=estimate.missing,
            problem=estimate.problem,
        )
    total = breakdown.total_paise
    return EstimateOut(
        platform=estimate.platform,
        complete=True,
        total_paise=total,
        items_subtotal_paise=breakdown.items_subtotal_paise,
        fees_total_paise=breakdown.fees_total_paise,
        discounts_total_paise=breakdown.discounts_total_paise,
        fees=tuple(
            FeeOut(
                kind=str(line.kind),
                listed_paise=line.listed_paise,
                charged_paise=line.charged_paise,
                waived_reason=line.waived_reason,
            )
            for line in breakdown.fee_lines
        ),
        discounts=tuple(
            DiscountOut(code=line.code, kind=str(line.kind), amount_paise=line.amount_paise)
            for line in breakdown.discount_lines
        ),
        skipped_offers=tuple(
            SkippedOut(code=skipped.code, reason=skipped.reason)
            for skipped in breakdown.skipped_offers
        ),
        cheapest=best_total is not None and total == best_total,
        extra_paise=None if best_total is None else total - best_total,
    )


def checkout_out(
    result: Checkout, user: UserRecord, catalog: Catalog, warnings: list[str]
) -> CheckoutOut:
    return CheckoutOut(
        synthetic=catalog.synthetic,
        note=catalog.note,
        alert=result.alert,
        same_platform=result.same_platform,
        message=result.message,
        list_platforms=result.platforms_in_list,
        estimates=tuple(estimate_out(e, result.best_total_paise) for e in result.estimates),
        best_platform=result.best_platform,
        best_total_paise=result.best_total_paise,
        settings=CheckoutSettingsOut(
            bank=user.bank, memberships=user.memberships, first_order=user.first_order
        ),
        warnings=tuple(warnings),
    )


def shopping_routes(
    auth: Auth,
    lists: ListStore | None,
    source: CatalogSource,
    terms: TermsSource,
    today: Callable[[], date],
) -> APIRouter:
    router = APIRouter(prefix="/list", tags=["list"])

    def owner_and_store(request: Request) -> tuple[UserRecord, ListStore]:
        auth.require_store()  # accounts off: 503
        user = auth.require(request)  # guest: 401
        if lists is None:
            raise HTTPException(status_code=503, detail=NOT_SET_UP)
        return user, lists

    @router.get("")
    def show(request: Request) -> ListOut:
        user, store = owner_and_store(request)
        return list_out(store.items(user.id), source.get())

    @router.post("/items", status_code=201)
    def add(body: AddItemRequest, request: Request) -> ListItemOut:
        user, store = owner_and_store(request)
        catalog = source.get()
        product = find_product(catalog, body.product_id)
        if product is None:
            raise HTTPException(status_code=404, detail="no such product")
        listing = pick_listing(product, body.platform)
        try:
            record = store.add(
                user.id,
                product_id=product.id,
                name=product.name,
                size_label=product.size_label,
                platform=listing.platform,
                listing_id=listing.listing_id,
                price_paise=listing.price_paise,
                quantity=body.quantity,
            )
        except ListFull as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return item_out(record, catalog)

    @router.patch("/items/{item_id}")
    def change(item_id: int, body: ChangeItemRequest, request: Request) -> ListItemOut:
        user, store = owner_and_store(request)
        if body.quantity is None and body.platform is None:
            raise HTTPException(status_code=422, detail="nothing to change")
        current = store.get(user.id, item_id)
        if current is None:
            raise HTTPException(status_code=404, detail="no such list item")
        catalog = source.get()
        target = None
        if body.platform is not None:
            product = find_product(catalog, current.product_id)
            if product is None:
                raise HTTPException(
                    status_code=409, detail="this product is no longer in the catalog"
                )
            listing = pick_listing(product, body.platform)
            target = Target(listing.platform, listing.listing_id, listing.price_paise)
        updated = store.update(user.id, item_id, quantity=body.quantity, target=target)
        return item_out(updated, catalog)

    @router.delete("/items/{item_id}")
    def remove(item_id: int, request: Request) -> dict[str, str]:
        user, store = owner_and_store(request)
        if not store.remove(user.id, item_id):
            raise HTTPException(status_code=404, detail="no such list item")
        return {"status": "removed"}

    @router.get("/checkout")
    def checkout(request: Request) -> CheckoutOut:
        user, store = owner_and_store(request)
        catalog = source.get()
        entries: list[ListEntry] = []
        warnings: list[str] = []
        for record in store.items(user.id):
            product = find_product(catalog, record.product_id)
            if product is None:
                label = f"{record.name} {record.size_label}"
                warnings.append(f"{label} is no longer in the catalog and was left out")
                continue
            entries.append(
                ListEntry(product=product, quantity=record.quantity, platform=record.platform)
            )
        cart = Cart(
            as_of=today(),
            bank=user.bank,
            is_first_order=user.first_order,
            memberships=frozenset(user.memberships),
        )
        result = check_list(entries, catalog.platforms, terms.get(), cart)
        return checkout_out(result, user, catalog, warnings)

    return router
