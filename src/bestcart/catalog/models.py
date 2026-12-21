"""Catalog models. A catalog must be labelled synthetic and is checked when it is loaded."""

from typing import Literal, Self

from pydantic import model_validator

from bestcart.models import DomainModel
from bestcart.money import Paise


class Section(DomainModel):
    id: str
    name: str


class CatalogListing(DomainModel):
    """One platform's listing of a product. Prices are integer paise."""

    platform: str
    listing_id: str
    price_paise: Paise
    available: bool = True


class Product(DomainModel):
    id: str
    name: str
    brand: str
    size_label: str
    section: str
    listings: tuple[CatalogListing, ...]


def _no_duplicates(label: str, values: list[str]) -> None:
    repeated = sorted({value for value in values if values.count(value) > 1})
    if repeated:
        raise ValueError(f"duplicate {label}: {repeated}")


class Catalog(DomainModel):
    synthetic: Literal[True]
    note: str
    seed: int
    platforms: tuple[str, ...]
    sections: tuple[Section, ...]
    products: tuple[Product, ...]

    @model_validator(mode="after")
    def _check_references(self) -> Self:
        section_ids = [section.id for section in self.sections]
        _no_duplicates("section ids", section_ids)
        _no_duplicates("product ids", [product.id for product in self.products])
        _no_duplicates(
            "listing ids",
            [item.listing_id for product in self.products for item in product.listings],
        )
        for product in self.products:
            if product.section not in section_ids:
                raise ValueError(f"{product.id} is in an unknown section {product.section!r}")
            names = [item.platform for item in product.listings]
            if len(names) < 2:
                raise ValueError(f"{product.id} must be stocked by at least two platforms")
            _no_duplicates(f"platforms for {product.id}", names)
            unknown = sorted(set(names) - set(self.platforms))
            if unknown:
                raise ValueError(f"{product.id} names unknown platforms: {unknown}")
        used = {product.section for product in self.products}
        empty = [section_id for section_id in section_ids if section_id not in used]
        if empty:
            raise ValueError(f"sections with no products: {empty}")
        return self
