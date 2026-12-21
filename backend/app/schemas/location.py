from pydantic import BaseModel, Field, model_validator


class LocationCreate(BaseModel):
    building_name: str = Field(..., min_length=1, max_length=100)
    address: str = Field(..., min_length=1, max_length=255)


class LocationUpdate(BaseModel):
    building_name: str = Field(..., min_length=1, max_length=100)
    address: str = Field(..., min_length=1, max_length=255)


class LocationPatch(BaseModel):
    building_name: str | None = Field(
        default=None, min_length=1, max_length=100
    )
    address: str | None = Field(
        default=None, min_length=1, max_length=255
    )

    @model_validator(mode="after")
    def reject_null_fields(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"'{field}' cannot be null")
        return self