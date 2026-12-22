from ipaddress import IPv4Address, IPv6Address
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

InterfaceStatus = Literal["up", "down", "unknown"]


class NetworkInterfaceCreate(BaseModel):
    interface_name: str = Field(..., min_length=1, max_length=100)
    ip_address: IPv4Address | IPv6Address | None = Field(default=None)
    mac_address: str | None = Field(
        default=None,
        pattern=r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$",
    )
    interface_status: InterfaceStatus = Field(default="unknown")
    device_id: int = Field(..., gt=0)


class NetworkInterfaceUpdate(BaseModel):
    interface_name: str = Field(..., min_length=1, max_length=100)
    ip_address: IPv4Address | IPv6Address | None = Field(default=None)
    mac_address: str | None = Field(
        default=None,
        pattern=r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$",
    )
    interface_status: InterfaceStatus = Field(default="unknown")
    device_id: int = Field(..., gt=0)


class NetworkInterfacePatch(BaseModel):
    interface_name: str | None = Field(default=None, min_length=1, max_length=100)
    ip_address: IPv4Address | IPv6Address | None = Field(default=None)
    mac_address: str | None = Field(
        default=None,
        pattern=r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$",
    )
    interface_status: InterfaceStatus | None = Field(default=None)
    device_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def reject_explicit_nulls(self):
        """Reject nulls for non-nullable columns in public.network_interfaces."""
        non_nullable_fields = {"interface_name", "interface_status", "device_id"}
        for field_name in self.model_fields_set & non_nullable_fields:
            if getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class NetworkInterfaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: int
    interface_name: str
    ip_address: str | None = None
    mac_address: str | None = None
    interface_status: InterfaceStatus