import enum
from decimal import Decimal
from typing import Optional

from sqlalchemy import Enum, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class BillingType(str, enum.Enum):
    WEIGHT = "WEIGHT"
    PIECE = "PIECE"


class WeightSource(str, enum.Enum):
    SOILED = "SOILED"
    CALCULATED = "CALCULATED"
    FRESH = "FRESH"


class Department(Base):
    __tablename__ = "departments"

    hotel_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hotels.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    billing_type: Mapped[BillingType] = mapped_column(Enum(BillingType), nullable=False)
    price_per_kg: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    weight_source: Mapped[Optional[WeightSource]] = mapped_column(
        Enum(WeightSource), nullable=True
    )
