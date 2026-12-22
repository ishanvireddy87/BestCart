"""SQL tables: comparison history and accounts. Amounts are integer paise, never floats."""

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(80))
    theme: Mapped[str] = mapped_column(String(10))
    bank: Mapped[str | None] = mapped_column(String(40))
    memberships: Mapped[list[str]] = mapped_column(JSON)
    first_order: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    failed_logins: Mapped[int]
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SessionRow(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ComparisonRow(Base):
    __tablename__ = "comparisons"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    request_text: Mapped[str] = mapped_column(String(500))
    as_of: Mapped[date] = mapped_column(Date)
    explanation: Mapped[str | None] = mapped_column(Text)
    explanation_source: Mapped[str | None] = mapped_column(String(20))
    warnings: Mapped[list[str]] = mapped_column(JSON)
    platforms: Mapped[list["PlatformRow"]] = relationship(
        back_populates="comparison",
        order_by="PlatformRow.position",
        cascade="all, delete-orphan",
    )


class PlatformRow(Base):
    __tablename__ = "comparison_platforms"

    id: Mapped[int] = mapped_column(primary_key=True)
    comparison_id: Mapped[int] = mapped_column(
        ForeignKey("comparisons.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    platform: Mapped[str] = mapped_column(String(50))
    synthetic: Mapped[bool]
    complete: Mapped[bool]
    total_paise: Mapped[int | None] = mapped_column(BigInteger)
    items_subtotal_paise: Mapped[int | None] = mapped_column(BigInteger)
    fees_total_paise: Mapped[int | None] = mapped_column(BigInteger)
    discounts_total_paise: Mapped[int | None] = mapped_column(BigInteger)
    missing: Mapped[list[str]] = mapped_column(JSON)
    problem: Mapped[str | None] = mapped_column(Text)
    comparison: Mapped[ComparisonRow] = relationship(back_populates="platforms")


class ListItemRow(Base):
    __tablename__ = "list_items"
    __table_args__ = (UniqueConstraint("user_id", "product_id", name="uq_list_user_product"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    product_id: Mapped[str] = mapped_column(String(120))
    name: Mapped[str] = mapped_column(String(160))
    size_label: Mapped[str] = mapped_column(String(40))
    platform: Mapped[str] = mapped_column(String(50))
    listing_id: Mapped[str] = mapped_column(String(160))
    price_paise: Mapped[int] = mapped_column(BigInteger)
    quantity: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
