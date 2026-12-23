from datetime import datetime
from decimal import Decimal
from sqlalchemy import ForeignKey, Integer, Numeric, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PingMeasurement(Base):
    __tablename__ = "ping_measurements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[int] = mapped_column(
        ForeignKey("devices.id"),
        nullable=False,
    )
    measured_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
    )
    packets_sent: Mapped[int] = mapped_column(Integer, nullable=False)
    packets_received: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_rtt_ms: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    check_status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="unknown")
    error: Mapped[str | None] = mapped_column(String(255), nullable=True)
