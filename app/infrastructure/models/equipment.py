from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Equipment(Base):
    __tablename__ = "equipment"
    __table_args__ = (
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_equipment_name_not_blank"),
        UniqueConstraint("name", name="uq_equipment_name"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))


class ResourceEquipment(Base):
    __tablename__ = "resource_equipment"
    __table_args__ = (
        Index("ix_resource_equipment_equipment_resource", "equipment_id", "resource_id"),
    )

    resource_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("resources.id", ondelete="CASCADE"), primary_key=True
    )
    equipment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("equipment.id", ondelete="CASCADE"), primary_key=True
    )
