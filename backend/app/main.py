from fastapi import FastAPI, HTTPException
from app.schemas.device import DeviceCreate, DeviceUpdate, DevicePatch

app = FastAPI(
    title="NetOps API",
    description="IT Infrastructure and Network Operations Platform",
    version="0.1.0",
)

# Temporary in-memory store until SQLAlchemy/PostgreSQL is wired up
devices: list[dict] = []
next_id = 1


def _find_device(device_id: int) -> tuple[int, dict] | None:
    """Return (index, device) for matching ID, or None if missing."""
    for index, device in enumerate(devices):
        if device["id"] == device_id:
            return index, device
    return None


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


@app.get("/api/devices/{device_id}")
def get_device(device_id: int):
    """Retrieve a single device by ID, or raise 404 if not found."""
    match = _find_device(device_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return match[1]


@app.post("/api/devices", status_code=201)
def create_device(device: DeviceCreate):
    """Validate and store a new device, returning the record with its assigned ID."""
    global next_id
    new_device = {
        "id": next_id,
        "name": device.name,
        "ip_address": str(device.ip_address),
        "device_type": device.device_type,
        "location": device.location,
        "operating_system": device.operating_system,
    }
    next_id += 1
    devices.append(new_device)
    return new_device


@app.put("/api/devices/{device_id}")
def update_device(device_id: int, updated_device: DeviceUpdate):
    """Replace an existing device by ID, or raise 404 if not found."""
    match = _find_device(device_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Device not found")

    index, _ = match
    devices[index] = {
        "id": device_id,
        "name": updated_device.name,
        "ip_address": str(updated_device.ip_address),
        "device_type": updated_device.device_type,
        "location": updated_device.location,
        "operating_system": updated_device.operating_system,
    }
    return devices[index]


@app.patch("/api/devices/{device_id}")
def patch_device_data(device_id: int, device_patch: DevicePatch):
    """Partially update an existing device by ID, or raise 404 if not found."""
    match = _find_device(device_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Device not found")

    index, _ = match
    updates = device_patch.model_dump(exclude_unset=True)
    if "ip_address" in updates and updates["ip_address"] is not None:
        updates["ip_address"] = str(updates["ip_address"])

    devices[index].update(updates)
    return devices[index]


@app.delete("/api/devices/{device_id}")
def delete_device(device_id: int):
    """Delete a device by ID and return the removed record, or raise 404."""
    match = _find_device(device_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Device not found")

    index, _ = match
    deleted_device = devices.pop(index)
    return {"message": "Device deleted successfully", "device": deleted_device}
@app.delete("/api/devices")
def delete_all_devices():
    """Delete all devices and return a confirmation message."""
    devices.clear()
    return {"message": "All devices deleted successfully"}