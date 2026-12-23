from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, Numeric, String,Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class RipeMeasurement(Base):
    __tablename__ = "ripe_measurements"

    msm_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    measurement_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    measurement_type: Mapped[str] = mapped_column(String(50), nullable=False)
    destination: Mapped[str | None] = mapped_column(String(255), nullable=True)

    results: Mapped[list["RipePingResult"]] = relationship(
        back_populates="measurement",
    )


class RipeProbe(Base):
    __tablename__ = "ripe_probes"

    probe_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    address_family: Mapped[int | None] = mapped_column(Integer, nullable=True)

    results: Mapped[list["RipePingResult"]] = relationship(
        back_populates="probe",
    )


class RipePingResult(Base):
    __tablename__ = "ripe_ping_results"
    __table_args__ = (
    Index("idx_ripe_results_measurement_time", "msm_id", "measured_at"),
    Index("idx_ripe_results_probe_time", "probe_id", "measured_at"),
)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    msm_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ripe_measurements.msm_id"),
        nullable=False,
    )
    probe_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ripe_probes.probe_id"),
        nullable=False,
    )
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    packets_sent: Mapped[int] = mapped_column(Integer, nullable=False)
    packets_received: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_rtt_ms: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    min_rtt_ms: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    max_rtt_ms: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)

    measurement: Mapped["RipeMeasurement"] = relationship(back_populates="results")
    probe: Mapped["RipeProbe"] = relationship(back_populates="results")