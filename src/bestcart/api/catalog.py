"""Catalog routes: browse the sections and compare one product's price across platforms."""

from fastapi import APIRouter, HTTPException

from bestcart.api.schemas import (
    CatalogOut,
    PlatformPriceOut,
    ProductCompareOut,
    ProductSummary,
    SectionOut,
)
from bestcart.catalog.models import Catalog, Product
from bestcart.catalog.queries import (
    available_listings,
    cheapest,
    find_product,
    unavailable_listings,
)
from bestcart.catalog.store import CatalogError, load_catalog


class CatalogSource:
    """Holds the catalog, loading the committed file on first use."""

    def __init__(self, catalog: Catalog | None = None) -> None:
        self._catalog = catalog

    def get(self) -> Catalog:
        if self._catalog is None:
            try:
                self._catalog = load_catalog()
            except CatalogError as exc:
                message = f"catalog not available: {exc}"
                raise HTTPException(status_code=503, detail=message) from exc
        return self._catalog


def to_summary(product: Product) -> ProductSummary:
    best = cheapest(product)
    return ProductSummary(
        id=product.id,
        name=product.name,
        brand=product.brand,
        size_label=product.size_label,
        section=product.section,
        from_price_paise=None if best is None else best.price_paise,
        cheapest_platform=None if best is None else best.platform,
        available_on=len(available_listings(product)),
    )


def to_prices(product: Product, synthetic: bool) -> tuple[PlatformPriceOut, ...]:
    live = available_listings(product)
    prices = [
        PlatformPriceOut(
            platform=item.platform,
            listing_id=item.listing_id,
            price_paise=item.price_paise,
            available=True,
            extra_paise=item.price_paise - live[0].price_paise,
            cheapest=item.price_paise == live[0].price_paise,
            synthetic=synthetic,
        )
        for item in live
    ]
    prices += [
        PlatformPriceOut(
            platform=item.platform,
            listing_id=item.listing_id,
            price_paise=item.price_paise,
            available=False,
            synthetic=synthetic,
        )
        for item in unavailable_listings(product)
    ]
    return tuple(prices)


def catalog_routes(source: CatalogSource) -> APIRouter:
    router = APIRouter(prefix="/catalog", tags=["catalog"])

    @router.get("")
    def sections() -> CatalogOut:
        catalog = source.get()
        grouped: dict[str, list[ProductSummary]] = {section.id: [] for section in catalog.sections}
        for product in catalog.products:
            grouped[product.section].append(to_summary(product))
        return CatalogOut(
            synthetic=catalog.synthetic,
            note=catalog.note,
            sections=tuple(
                SectionOut(id=section.id, name=section.name, products=tuple(grouped[section.id]))
                for section in catalog.sections
            ),
        )

    @router.get("/products/{product_id}/compare")
    def compare(product_id: str) -> ProductCompareOut:
        catalog = source.get()
        product = find_product(catalog, product_id)
        if product is None:
            raise HTTPException(status_code=404, detail="no such product")
        return ProductCompareOut(
            product=to_summary(product), prices=to_prices(product, catalog.synthetic)
        )

    return router
