from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RipeMeasurementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    msm_id: int
    measurement_name: str | None = None
    measurement_type: str
    destination: str | None = None


class RipeProbeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    probe_id: int
    address_family: int | None = None


class RipePingResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    msm_id: int
    probe_id: int
    measured_at: datetime
    packets_sent: int
    packets_received: int
    avg_rtt_ms: Decimal | None = None
    min_rtt_ms: Decimal | None = None
    max_rtt_ms: Decimal | None = None


class RipeMeasurementImport(BaseModel):
    msm_id: int = Field(..., gt=0)
    measurement_name: str | None = Field(default=None, max_length=150)
    measurement_type: str = Field(default="ping", min_length=1, max_length=50)
    destination: str | None = Field(default=None, max_length=255)


class RipePingResultImport(BaseModel):
    probe_id: int = Field(..., gt=0)
    address_family: int | None = Field(default=None, ge=4, le=6)
    measured_at: datetime
    packets_sent: int = Field(..., ge=0)
    packets_received: int = Field(..., ge=0)
    avg_rtt_ms: Decimal | None = Field(default=None, ge=0)
    min_rtt_ms: Decimal | None = Field(default=None, ge=0)
    max_rtt_ms: Decimal | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_packets_and_rtt(self):
        if self.packets_received > self.packets_sent:
            raise ValueError("packets_received cannot exceed packets_sent")
        if (
            self.min_rtt_ms is not None
            and self.max_rtt_ms is not None
            and self.min_rtt_ms > self.max_rtt_ms
        ):
            raise ValueError("min_rtt_ms cannot exceed max_rtt_ms")
        return self


class RipeImportRequest(BaseModel):
    measurement: RipeMeasurementImport
    results: list[RipePingResultImport] = Field(default_factory=list)


class RipeImportSummary(BaseModel):
    msm_id: int
    probes_upserted: int
    results_inserted: int