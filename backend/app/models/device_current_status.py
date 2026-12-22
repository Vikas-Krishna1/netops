from datetime import datetime
from decimal import Decimal
from sqlalchemy import ForeignKey, Integer, Numeric, String, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DeviceCurrentStatus(Base):
    __tablename__ = "device_current_status"

    device_id: Mapped[int] = mapped_column(
        ForeignKey("devices.id"),
        primary_key=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="unknown",
        server_default="unknown",
    )
    last_checked: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    response_time_ms: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 3),
        nullable=True,
    )
    consecutive_failures: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )