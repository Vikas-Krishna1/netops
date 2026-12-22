from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ImportStatus = Literal["pending", "processing", "completed", "failed"]


class CicFlowRecordCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=100)
    features: dict[str, Any] = Field(default_factory=dict)


class DatasetImportCreate(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    records: list[CicFlowRecordCreate] = Field(default_factory=list)
    fail_on_empty: bool = Field(default=False)


class DatasetImportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    imported_at: datetime
    record_count: int
    import_status: ImportStatus


class CicFlowRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    import_id: int
    label: str
    features: dict[str, Any]