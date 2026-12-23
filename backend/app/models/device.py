
from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column,relationship

from app.models.base import Base


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id"),
        nullable=False
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    device_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    operating_system: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    incidents = relationship(
    "Incident",
    secondary="incident_devices",
    back_populates="devices",
    lazy="selectin",
)
