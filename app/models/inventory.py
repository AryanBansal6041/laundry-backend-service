from sqlalchemy import ForeignKey, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class LiveInventoryBalance(Base):
    __tablename__ = "live_inventory_balance"
    __table_args__ = (
        UniqueConstraint("hotel_id", "dept_id", "item_id", name="uq_hotel_dept_item"),
    )

    hotel_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hotels.id"), nullable=False
    )
    dept_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id"), nullable=False
    )
    item_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("items_master.id"), nullable=False
    )
    qty_in_laundry: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_damaged_by_laundry: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
