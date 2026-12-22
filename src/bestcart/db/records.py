"""Plain records the stores read and write, independent of the SQL tables."""

from datetime import date, datetime

from bestcart.models import DomainModel


class PlatformRecord(DomainModel):
    platform: str
    synthetic: bool
    complete: bool
    total_paise: int | None = None
    items_subtotal_paise: int | None = None
    fees_total_paise: int | None = None
    discounts_total_paise: int | None = None
    missing: tuple[str, ...] = ()
    problem: str | None = None


class ComparisonRecord(DomainModel):
    id: int | None = None
    created_at: datetime | None = None
    request_text: str
    as_of: date
    explanation: str | None = None
    explanation_source: str | None = None
    warnings: tuple[str, ...] = ()
    platforms: tuple[PlatformRecord, ...] = ()


class UserRecord(DomainModel):
    """A person's account, without the password hash."""

    id: int
    email: str
    display_name: str = ""
    theme: str = "system"
    bank: str | None = None
    memberships: tuple[str, ...] = ()
    first_order: bool = False
    created_at: datetime | None = None


class Credentials(DomainModel):
    """What a sign-in check needs: the account, its password hash and whether it is locked."""

    user: UserRecord
    password_hash: str
    locked: bool


class ListItemRecord(DomainModel):
    """One line of a person's saved list: what, how many, and which app at what price."""

    id: int
    product_id: str
    name: str
    size_label: str
    platform: str
    listing_id: str
    price_paise: int
    quantity: int
    created_at: datetime
