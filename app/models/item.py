from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class ItemsMaster(Base):
    __tablename__ = "items_master"

    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
