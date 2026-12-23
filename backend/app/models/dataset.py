from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, func,Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class DatasetImport(Base):
    __tablename__ = "dataset_imports"
   
  

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
    )
    record_count: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default="0",
    )
    import_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    flows: Mapped[list["CicFlowRecord"]] = relationship(
        back_populates="dataset_import",
        cascade="all, delete-orphan",
    )


class CicFlowRecord(Base):
    __tablename__ = "cic_flow_records"
    __table_args__ = (
        Index("idx_cic_flow_import", "import_id"),
        Index("idx_cic_flow_label", "label"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    import_id: Mapped[int] = mapped_column(
        ForeignKey("dataset_imports.id"),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    features: Mapped[dict] = mapped_column(JSONB, nullable=False)

    dataset_import: Mapped["DatasetImport"] = relationship(back_populates="flows")