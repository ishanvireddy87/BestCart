"""The interface every platform implements.

An adapter hides everything platform-specific (where the data comes from, how it is
parsed) behind three methods. Fixture adapters read synthetic JSON; real adapters (MCP,
screenshot capture) arrive in Step 7 and implement the same interface.
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import ClassVar

from bestcart.models import Listing, Offer, OrderLine, PlatformQuote


class AdapterError(Exception):
    """Base class for adapter failures, so the orchestrator can catch one type."""


class ListingNotFound(AdapterError):
    """The platform has no listing with that id."""


class ListingUnavailable(AdapterError):
    """The listing exists but cannot be ordered right now."""


class PlatformAdapter(ABC):
    """One delivery platform.

    Subclasses set two class attributes:
    - name: the platform name shown to users, for example "Swiggy".
    - synthetic: True if the data is fixture data, False if it comes from the real platform.
    """

    name: ClassVar[str]
    synthetic: ClassVar[bool]

    @abstractmethod
    def search(self, query: str, limit: int = 10) -> list[Listing]:
        """Return listings that match the query, best match first, at most `limit`.

        A blank query browses the catalog. Results are deterministic: the same call
        returns the same listings in the same order.
        """

    @abstractmethod
    def get_quote(self, lines: Sequence[OrderLine]) -> PlatformQuote:
        """Price the order lines on this platform: items, fees and current offers.

        Raises ValueError for no lines, ListingNotFound for an unknown listing id and
        ListingUnavailable for a listing that cannot be ordered.
        """

    @abstractmethod
    def get_offers(self) -> list[Offer]:
        """Return the platform's current offers."""
