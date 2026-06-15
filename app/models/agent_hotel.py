from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class AgentHotelMapping(Base):
    __tablename__ = "agent_hotel_mappings"
    __table_args__ = (
        UniqueConstraint("agent_id", "hotel_id", name="uq_agent_hotel"),
    )

    agent_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    hotel_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hotels.id"), nullable=False
    )
