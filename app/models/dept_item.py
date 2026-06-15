from decimal import Decimal
from typing import Optional

from sqlalchemy import ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class DeptItemConfig(Base):
    __tablename__ = "dept_item_config"
    __table_args__ = (
        UniqueConstraint("dept_id", "item_id", name="uq_dept_item"),
    )

    dept_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id"), nullable=False
    )
    item_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("items_master.id"), nullable=False
    )
    price_per_piece: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    calculated_weight: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 4), nullable=True
    )
