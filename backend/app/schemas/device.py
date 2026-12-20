from pydantic import BaseModel, Field, IPvAnyAddress, IPvAnyNetwork

# Define a Pydantic model for the device schema
#Device model has :
# name: Name of the device
# ip_address: IP address of the device
# device_type: Type of the device
# location: Location of the device
# operating_system: Operating system of the device
# Defines Device model with fields and 
# their types, along with descriptions
# for each field. The model uses
# Pydantic's BaseModel and Field 
# for validation and documentation purposes.
class DeviceCreate(BaseModel):
    name:str = Field(..., description="Name of the device")
    ip_address: IPvAnyAddress = Field(..., description="IP address of the device")
    device_type: str = Field(..., description="Type of the device")
    location: str = Field(..., description="Location of the device")
    operating_system: str = Field(..., description="Operating system of the device")
class DeviceUpdate(BaseModel):
    name: str = Field(..., description="Name of the device")
    ip_address: IPvAnyAddress = Field(..., description="IP address of the device")
    device_type: str = Field(..., description="Type of the device")
    location: str = Field(..., description="Location of the device")
    operating_system: str = Field(..., description="Operating system of the device")
class DevicePatch(BaseModel):
    """Request payload for partially updating an existing device."""

    name: str | None = Field(default=None, description="Name of the device")
    ip_address: IPvAnyAddress | None = Field(default=None, description="IP address of the device")
    device_type: str | None = Field(default=None, description="Type of the device")
    location: str | None = Field(default=None, description="Location of the device")
    operating_system: str | None = Field(default=None, description="Operating system of the device")
    