import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base


class ChallanType(str, enum.Enum):
    PICKUP = "PICKUP"
    DELIVERY = "DELIVERY"


class Challan(Base):
    __tablename__ = "challans"
    __table_args__ = (
        UniqueConstraint("challan_number", "challan_type", "hotel_id", name="uq_challan_number_type_hotel"),
    )

    challan_type: Mapped[ChallanType] = mapped_column(Enum(ChallanType), nullable=False)
    challan_number: Mapped[str] = mapped_column(String(100), nullable=False)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hotels.id"), nullable=False
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    image_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    entry_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_edited_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    edited_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    departments: Mapped[list["ChallanDepartment"]] = relationship(
        back_populates="challan", lazy="selectin", cascade="all, delete-orphan"
    )


class ChallanDepartment(Base):
    __tablename__ = "challan_departments"
    __table_args__ = (
        UniqueConstraint("challan_id", "dept_id", name="uq_challan_dept"),
    )

    challan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("challans.id"), nullable=False
    )
    dept_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id"), nullable=False
    )
    soiled_weight: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    fresh_weight: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2), nullable=True
    )

    challan: Mapped["Challan"] = relationship(back_populates="departments")
    items: Mapped[list["ChallanItem"]] = relationship(
        back_populates="challan_department", lazy="selectin", cascade="all, delete-orphan"
    )


class ChallanItem(Base):
    __tablename__ = "challan_items"

    challan_dept_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("challan_departments.id"), nullable=False
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("items_master.id"), nullable=False
    )
    qty: Mapped[int] = mapped_column(Integer, default=0)
    damaged_qty: Mapped[int] = mapped_column(Integer, default=0)
    applied_damage_delta: Mapped[int] = mapped_column(Integer, default=0)

    challan_department: Mapped["ChallanDepartment"] = relationship(back_populates="items")
