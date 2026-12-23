from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

DeviceStatusLiteral = Literal["online", "offline", "unreachable", "unknown", "monitoring_error"]


class MonitoringCheckCreate(BaseModel):
    device_id: int = Field(..., gt=0)
    status: DeviceStatusLiteral
    packets_sent: int = Field(..., ge=0)
    packets_received: int = Field(..., ge=0)
    avg_rtt_ms: Decimal | None = Field(default=None, ge=0)
    error: str | None = Field(default=None, max_length=255)
    measured_at: datetime | None = Field(default=None)

    @model_validator(mode="after")
    def validate_packets(self):
        """Enforce chk_packets_received against chk_packets_sent."""
        if self.packets_received > self.packets_sent:
            raise ValueError("packets_received cannot exceed packets_sent")
        return self


class DeviceCurrentStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    device_id: int
    status: DeviceStatusLiteral
    last_checked: datetime | None = None
    response_time_ms: Decimal | None = None
    consecutive_failures: int


class PingMeasurementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: int
    measured_at: datetime
    packets_sent: int
    packets_received: int
    avg_rtt_ms: Decimal | None = None


class MonitoringCheckResult(BaseModel):
    measurement: PingMeasurementResponse
    current_status: DeviceCurrentStatusResponse