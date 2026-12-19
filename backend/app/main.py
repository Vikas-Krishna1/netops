from fastapi import FastAPI, HTTPException
from app.schemas.device import DeviceCreate, DeviceUpdate

# Initialize the FastAPI application with OpenAPI metadata
app = FastAPI(
    title="NetOps API",
    description="IT Infrastructure and Network Operations Platform",
    version="0.1.0",
)

# Temporary in-memory store for devices until SQLAlchemy/PostgreSQL is wired up
devices = []


@app.get("/")
def root():
    """Return a welcome message to verify the API is reachable."""
    return {"message": "Welcome to NetOps"}


@app.get("/health")
def health_check():
    """Lightweight liveness check for probes and load balancers."""
    return {"status": "healthy"}


@app.get("/api/devices")
def get_devices():
    """Return all devices currently held in memory."""
    return devices


@app.post("/api/devices", status_code=201)
def create_device(device: DeviceCreate):
    """Validate and append a new device, returning the stored record with its assigned ID."""
    new_device = {
        # Sequential 1-based ID (replace with DB primary key or monotonic counter later)
        "id": len(devices) + 1,
        "name": device.name,
        # Cast IP types (e.g., IPvAnyAddress) to str for JSON serialization and consistent lookups
        "ip_address": str(device.ip_address),
        "device_type": device.device_type,
        "location": device.location,
        "operating_system": device.operating_system,
    }
    devices.append(new_device)
    return new_device


@app.put("/api/devices/{device_id}")
def update_device(device_id: int, updated_device: DeviceUpdate):
    """Replace an existing device by ID, or raise 404 if no match exists."""
    # Linear scan over the in-memory list to locate the target record
    for index, device in enumerate(devices):
        if device["id"] == device_id:
            # Preserve the path ID while overwriting mutable fields
            devices[index] = {
                "id": device_id,
                "name": updated_device.name,
                "ip_address": str(updated_device.ip_address),
                "device_type": updated_device.device_type,
                "location": updated_device.location,
                "operating_system": updated_device.operating_system,
            }
            return devices[index]

    raise HTTPException(
        status_code=404, 
        detail="Device not found"
        )
@app.delete("/api/devices/{device_id}")
def delete_device(device_id: int):

    for index, device in enumerate(devices):
        if device["id"] == device_id:

            deleted_device = devices.pop(index)

            return {
                "message": "Device deleted successfully",
                "device": deleted_device
            }

    raise HTTPException(
        status_code=404,
        detail="Device not found"
    )