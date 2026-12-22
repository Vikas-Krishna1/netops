from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

IncidentSeverity = Literal["low", "medium", "high", "critical"]
IncidentStatus = Literal["open", "monitoring", "resolved"]


def _validate_timeline(
    first_detected: datetime | None,
    recovered_at: datetime | None,
    resolved_at: datetime | None,
) -> None:
    if first_detected is not None:
        if recovered_at is not None and recovered_at < first_detected:
            raise ValueError("recovered_at cannot be earlier than first_detected")
        if resolved_at is not None and resolved_at < first_detected:
            raise ValueError("resolved_at cannot be earlier than first_detected")


class IncidentCreate(BaseModel):
    incident_type: str = Field(..., min_length=1, max_length=100)
    severity: IncidentSeverity = Field(default="medium")
    status: IncidentStatus = Field(default="open")
    first_detected: datetime | None = Field(default=None)
    recovered_at: datetime | None = Field(default=None)
    resolved_at: datetime | None = Field(default=None)
    device_ids: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_dates(self):
        _validate_timeline(self.first_detected, self.recovered_at, self.resolved_at)
        return self


class IncidentPatch(BaseModel):
    incident_type: str | None = Field(default=None, min_length=1, max_length=100)
    severity: IncidentSeverity | None = Field(default=None)
    status: IncidentStatus | None = Field(default=None)
    first_detected: datetime | None = Field(default=None)
    recovered_at: datetime | None = Field(default=None)
    resolved_at: datetime | None = Field(default=None)

    @model_validator(mode="after")
    def reject_nulls_and_check_dates(self):
        non_nullable = {"incident_type", "severity", "status", "first_detected"}
        for name in self.model_fields_set & non_nullable:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        _validate_timeline(self.first_detected, self.recovered_at, self.resolved_at)
        return self


class IncidentDevicesAttach(BaseModel):
    device_ids: list[int] = Field(..., min_length=1)



class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_type: str
    severity: IncidentSeverity
    status: IncidentStatus
    first_detected: datetime
    recovered_at: datetime | None = None
    resolved_at: datetime | None = None
    device_ids: list[int] = Field(default_factory=list)

    @classmethod
    def from_incident(cls, incident):
        return cls(
            id=incident.id,
            incident_type=incident.incident_type,
            severity=incident.severity,
            status=incident.status,
            first_detected=incident.first_detected,
            recovered_at=incident.recovered_at,
            resolved_at=incident.resolved_at,
            device_ids=[device.id for device in incident.devices],
        )
