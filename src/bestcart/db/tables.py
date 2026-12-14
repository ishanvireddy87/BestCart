"""SQL tables for the comparison history. Amounts are integer paise columns, never floats."""

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Date, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class ComparisonRow(Base):
    __tablename__ = "comparisons"

    id: Mapped[int] = mapped_column(primary_key=True)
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
