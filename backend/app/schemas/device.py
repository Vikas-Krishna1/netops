
from pydantic import BaseModel, Field, model_validator


class DeviceCreate(BaseModel):
    """Request payload for registering a device."""

    name: str = Field(..., min_length=1, max_length=100)
    device_type: str = Field(..., min_length=1, max_length=50)
    location_id: int = Field(..., gt=0)
    operating_system: str | None = Field(
        default=None,
        max_length=100
    )


class DeviceUpdate(BaseModel):
    """Request payload for fully replacing device information."""

    name: str = Field(..., min_length=1, max_length=100)
    device_type: str = Field(..., min_length=1, max_length=50)
    location_id: int = Field(..., gt=0)
    operating_system: str | None = Field(
        default=None,
        max_length=100
    )


class DevicePatch(BaseModel):
    """Request payload for partially updating a device."""

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )
    device_type: str | None = Field(
        default=None,
        min_length=1,
        max_length=50
    )
    location_id: int | None = Field(default=None, gt=0)
    operating_system: str | None = Field(
        default=None,
        max_length=100
    )

    @model_validator(mode="after")
    def reject_explicit_nulls(self):
        """Reject nulls for fields that cannot be null in the database."""

        nullable_fields = {"operating_system"}

        for field_name in self.model_fields_set - nullable_fields:
            if getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")

        return self
class DeviceResponse(BaseModel):
    """Response payload for device information."""

    id: int
    name: str
    device_type: str
    location_id: int
    operating_system: str | None

    class Config:
        orm_mode = True