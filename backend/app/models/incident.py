
from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


incident_devices = Table(
    "incident_devices",
    Base.metadata,
    Column(
        "incident_id",
        ForeignKey("incidents.id"),
        primary_key=True,
    ),
    Column(
        "device_id",
        ForeignKey("devices.id"),
        primary_key=True,
    ),
)

Index(
    "idx_incident_devices_device",
    incident_devices.c.device_id,
)


class Incident(Base):
    __tablename__ = "incidents"

    __table_args__ = (
        Index("idx_incidents_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_type: Mapped[str] = mapped_column(String(100), nullable=False)
    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="medium",
        server_default="medium",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="open",
        server_default="open",
    )
    first_detected: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=func.current_timestamp(),
        server_default=func.current_timestamp(),
    )
    recovered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    devices = relationship(
        "Device",
        secondary=incident_devices,
        back_populates="incidents",
        lazy="selectin",
    )
