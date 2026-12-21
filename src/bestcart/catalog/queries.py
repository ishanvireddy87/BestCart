"""Questions to ask a catalog: what can be bought, where it is cheapest."""

from bestcart.catalog.models import Catalog, CatalogListing, Product


def find_product(catalog: Catalog, product_id: str) -> Product | None:
    for product in catalog.products:
        if product.id == product_id:
            return product
    return None


def available_listings(product: Product) -> list[CatalogListing]:
    """Listings that can be bought now, cheapest first; equal prices in platform order."""
    live = [item for item in product.listings if item.available]
    return sorted(live, key=lambda item: (item.price_paise, item.platform))


def unavailable_listings(product: Product) -> list[CatalogListing]:
    gone = [item for item in product.listings if not item.available]
    return sorted(gone, key=lambda item: item.platform)


def cheapest(product: Product) -> CatalogListing | None:
    live = available_listings(product)
    return live[0] if live else None
