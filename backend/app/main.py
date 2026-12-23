"""FastAPI application and REST endpoints for the NetOps platform.

This module defines the HTTP API surface for NetOps, including:
- Root and health/readiness endpoints (application liveness and PostgreSQL connectivity).
- CRUD endpoints for infrastructure entities: devices, locations, and network interfaces.
- Monitoring ingestion and querying: ping measurements, current device status, and
  automated incident lifecycle transitions (open -> monitoring) based on consecutive
  failure thresholds.
- Incident management endpoints with device association and timestamp ordering validation.
- RIPE Atlas measurement, probe, and ping-result queries plus transactional batch import.

Note:
    The input snippet ended mid-exception block inside `import_ripe_measurement_data`
    (`except SQLAlchemy`). The trailing `SQLAlchemyError` handler is preserved below
    without altering any logic.
"""

from datetime import datetime, timezone
from decimal import Decimal
from ipaddress import ip_address
from math import isfinite
from typing import Any
from fastapi import Request
from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from slowapi import Limiter
from app.core.database import get_db

from app.models import (
    CicFlowRecord,
    DatasetImport,
    Device,
    DeviceCurrentStatus,
    Incident,
    Location,
    NetworkInterface,
    PingMeasurement,
    RipeMeasurement,
    RipePingResult,
    RipeProbe,
)

from app.schemas.dataset import (
    CicFlowRecordCreate,
    CicFlowRecordResponse,
    DatasetImportCreate,
    DatasetImportResponse,
    ImportStatus,
)

from app.schemas.device import (
    DeviceCreate,
    DevicePatch,
    DeviceUpdate,
)

from app.schemas.incident import (
    IncidentCreate,
    IncidentPatch,
    IncidentResponse,
)

from app.schemas.location import (
    LocationCreate,
    LocationPatch,
    LocationUpdate,
)

from app.schemas.monitoring import (
    DeviceCurrentStatusResponse,
    DeviceStatusLiteral,
    MonitoringCheckCreate,
    MonitoringCheckResult,
    PingMeasurementResponse,
)

from app.schemas.network_interface import (
    NetworkInterfaceCreate,
    NetworkInterfacePatch,
    NetworkInterfaceUpdate,
)

from app.schemas.ripe import (
    RipeImportRequest,
    RipeImportSummary,
    RipeMeasurementResponse,
    RipePingResultResponse,
    RipeProbeResponse,
)
from app.core.exceptions import (
    register_exception_handlers
)
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.core.middleware import register_security_middleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.core.rate_limiter import limiter
from app.api.auth import router as auth_router

# ============================================================
# APPLICATION CONFIGURATION
# ============================================================

# Core FastAPI service instance exposed to ASGI servers (e.g., Uvicorn).
app = FastAPI(
    title="NetOps API",
    description="IT Infrastructure and Network Operations Platform",
    version="0.2.0",
)
register_exception_handlers(app)
register_security_middleware(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
    ],
    allow_headers=[
        "Authorization",
        "Content-Type",
    ],
)
app.state.limiter = limiter
app.state.limiter = limiter
app.add_exception_handler(
    RateLimitExceeded,
    _rate_limit_exceeded_handler
)
app.add_middleware(SlowAPIMiddleware)
app.include_router(
    auth_router,
    prefix="/api/auth",
    tags=["Authentication"],
)

# Number of consecutive offline monitoring checks required to open an incident.
FAILURE_THRESHOLD = 3
# Upper bound on dataset records accepted in a single import operation.
MAX_DATASET_RECORDS = 10_000
# Upper bound on RIPE Atlas ping results accepted in a single batch import.
MAX_RIPE_RESULTS = 50_000


# ============================================================
# SHARED HELPERS
# ============================================================

def utc_now_naive() -> datetime:
    """Return current UTC time without timezone information.

    Existing operational tables use PostgreSQL TIMESTAMP
    WITHOUT TIME ZONE.

    Returns:
        datetime: Current UTC wall-clock timestamp stripped of `tzinfo`.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_naive_utc(value: datetime | None) -> datetime | None:
    """Normalize datetime values to naive UTC.

    Aware datetimes are converted to UTC first so offsets are not silently
    dropped; naive datetimes are assumed to already represent UTC.

    Args:
        value: Optional datetime instance (aware or naive) to normalize.

    Returns:
        datetime | None: Naive UTC datetime, or `None` if `value` is `None`.
    """
    if value is None:
        return None

    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    return value


def commit_or_raise(
    db: Session,
    detail: str = "Database integrity constraint violated.",
) -> None:
    """Commit a transaction and safely handle database errors.

    Rolls back the active SQLAlchemy session on failure so subsequent
    operations on the same session are not left in an aborted state.

    Args:
        db: Active SQLAlchemy database session.
        detail: Client-facing error message used when an integrity constraint
            (e.g., foreign key, unique, or check constraint) is violated.

    Raises:
        HTTPException: 409 Conflict on `IntegrityError`, or 500 Internal
            Server Error on other `SQLAlchemyError` failures.
    """
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=detail)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="A database operation failed.",
        )


def get_or_404(
    db: Session,
    model: Any,
    record_id: int,
    resource_name: str,
):
    """Retrieve a database record or return HTTP 404.

    Validates primary-key positivity before querying so malformed/non-positive
    IDs return 422 rather than an ambiguous missing-row 404.

    Args:
        db: Active SQLAlchemy database session.
        model: ORM model class whose primary key matches `record_id`.
        record_id: Primary-key identifier to look up.
        resource_name: Human-readable entity label used in the 404 detail.

    Returns:
        Any: The loaded ORM model instance.

    Raises:
        HTTPException: 422 if `record_id <= 0`, or 404 if no row exists.
    """
    if record_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="ID must be greater than zero.",
        )

    record = db.get(model, record_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"{resource_name} not found.",
        )

    return record


def validate_date_range(
    since: datetime | None,
    until: datetime | None,
) -> None:
    """Ensure query date ranges are valid.

    Both bounds are normalized to naive UTC before comparison so mixed
    aware/naive query parameters cannot trigger a `TypeError`.

    Args:
        since: Optional inclusive lower bound timestamp.
        until: Optional inclusive upper bound timestamp.

    Raises:
        HTTPException: 422 Unprocessable Entity if `since` is later than `until`.
    """
    if since is not None and until is not None:
        if to_naive_utc(since) > to_naive_utc(until):
            raise HTTPException(
                status_code=422,
                detail="'since' cannot be later than 'until'.",
            )


def serialize_interface_updates(payload: dict) -> dict:
    """Convert IP address values into strings for ORM assignment.

    Args:
        payload: Dictionary of interface attributes (e.g., from Pydantic
            `model_dump()`), potentially containing an `ipaddress` object.

    Returns:
        dict: Shallow copy of `payload` with `ip_address` stringified if present.
    """
    result = dict(payload)

    if result.get("ip_address") is not None:
        result["ip_address"] = str(result["ip_address"])

    return result


def clean_json_value(value: Any) -> Any:
    """Recursively normalize JSON-compatible values.

    Non-finite floating-point values (`NaN`, `inf`, `-inf`) become `None`
    so payloads remain strictly JSON-serializable. Unsupported Python objects
    are rejected.

    Args:
        value: Arbitrary Python value to validate and sanitize.

    Returns:
        Any: Normalized JSON-compatible value.

    Raises:
        ValueError: If a dict contains non-string keys or if `value` is an
            unsupported type.
    """
    if value is None or isinstance(value, (str, bool, int)):
        return value

    if isinstance(value, float):
        return value if isfinite(value) else None

    if isinstance(value, list):
        return [clean_json_value(item) for item in value]

    if isinstance(value, dict):
        cleaned = {}

        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("JSON object keys must be strings.")

            cleaned[key] = clean_json_value(item)

        return cleaned

    raise ValueError(
        f"Unsupported JSON value type: {type(value).__name__}"
    )


def incident_payload(incident: Incident) -> dict:
    """Serialize an incident and its associated device IDs.

    Args:
        incident: ORM `Incident` instance with loaded `devices` relationship.

    Returns:
        dict: Response dictionary matching `IncidentResponse` fields.
    """
    return {
        "id": incident.id,
        "incident_type": incident.incident_type,
        "severity": incident.severity,
        "status": incident.status,
        "first_detected": incident.first_detected,
        "recovered_at": incident.recovered_at,
        "resolved_at": incident.resolved_at,
        "device_ids": [device.id for device in incident.devices],
    }


# ============================================================
# ROOT AND HEALTH
# ============================================================

@app.get("/")
def root():
    """Return basic service metadata and current API version.

    Returns:
        dict: Welcome message and application version string.
    """
    return {
        "message": "Welcome to NetOps",
        "version": app.version,
    }


@app.get("/health")
def health_check():
    """Application liveness check.

    Returns:
        dict: Static health status indicating the API process is running.
    """
    return {"status": "healthy"}


@app.get("/health/database")
def database_health(db: Session = Depends(get_db)):
    """Check whether PostgreSQL can execute a simple query.

    Args:
        db: Injected SQLAlchemy database session.

    Returns:
        dict: Health and database connection status.

    Raises:
        HTTPException: 503 Service Unavailable if the probe query fails.
    """
    try:
        db.execute(select(1))
        return {"status": "healthy", "database": "connected"}
    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable.",
        )


# ============================================================
# DEVICES
# ============================================================

@app.get("/api/db/devices")
def get_database_devices(db: Session = Depends(get_db)):
    """List all registered devices ordered by ascending ID.

    Args:
        db: Injected SQLAlchemy database session.

    Returns:
        list[Device]: All `Device` ORM records.
    """
    statement = select(Device).order_by(Device.id.asc())
    return db.scalars(statement).all()


@app.get("/api/db/devices/{device_id}")
def get_database_device(
    device_id: int,
    db: Session = Depends(get_db),
):
    """Fetch a single device by ID.

    Args:
        device_id: Target device primary key.
        db: Injected SQLAlchemy database session.

    Returns:
        Device: Matching device record.

    Raises:
        HTTPException: 422 for invalid ID or 404 if not found.
    """
    return get_or_404(db, Device, device_id, "Device")


@app.post("/api/db/devices", status_code=201)
def create_database_device(
    device: DeviceCreate,
    db: Session = Depends(get_db),
):
    """Create a new device associated with an existing location.

    Trims whitespace on string fields and normalizes blank/empty operating
    system values to `None`.

    Args:
        device: Validated creation payload.
        db: Injected SQLAlchemy database session.

    Returns:
        Device: Newly persisted and refreshed device record.

    Raises:
        HTTPException: 404 if referenced `location_id` does not exist, or
            409/500 on commit failure.
    """
    if db.get(Location, device.location_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Location not found.",
        )

    new_device = Device(
        name=device.name.strip(),
        device_type=device.device_type.strip(),
        location_id=device.location_id,
        operating_system=(
            device.operating_system.strip()
            if device.operating_system
            else None
        ),
    )

    db.add(new_device)
    commit_or_raise(db)
    db.refresh(new_device)

    return new_device


@app.put("/api/db/devices/{device_id}")
def update_database_device(
    device_id: int,
    device_update: DeviceUpdate,
    db: Session = Depends(get_db),
):
    """Replace all mutable fields of an existing device.

    Args:
        device_id: Target device primary key.
        device_update: Full replacement payload.
        db: Injected SQLAlchemy database session.

    Returns:
        Device: Updated and refreshed device record.

    Raises:
        HTTPException: 404 if device or target location does not exist, or
            409/500 on commit failure.
    """
    device = get_or_404(db, Device, device_id, "Device")

    if db.get(Location, device_update.location_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Location not found.",
        )

    device.name = device_update.name.strip()
    device.device_type = device_update.device_type.strip()
    device.location_id = device_update.location_id
    device.operating_system = (
        device_update.operating_system.strip()
        if device_update.operating_system
        else None
    )

    commit_or_raise(db)
    db.refresh(device)

    return device


@app.patch("/api/db/devices/{device_id}")
def patch_database_device(
    device_id: int,
    device_patch: DevicePatch,
    db: Session = Depends(get_db),
):
    """Partially update an existing device with only provided fields.

    Args:
        device_id: Target device primary key.
        device_patch: Partial update payload.
        db: Injected SQLAlchemy database session.

    Returns:
        Device: Updated and refreshed device record.

    Raises:
        HTTPException: 422 if no fields are provided, 404 if device or
            referenced location does not exist, or 409/500 on commit failure.
    """
    device = get_or_404(db, Device, device_id, "Device")

    # Only apply fields explicitly sent by the caller.
    updates = device_patch.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=422,
            detail="At least one field must be provided.",
        )

    if "location_id" in updates:
        if db.get(Location, updates["location_id"]) is None:
            raise HTTPException(
                status_code=404,
                detail="Location not found.",
            )

    for field, value in updates.items():
        if isinstance(value, str):
            value = value.strip()

        setattr(device, field, value)

    commit_or_raise(db)
    db.refresh(device)

    return device


@app.delete("/api/db/devices/{device_id}")
def delete_database_device(
    device_id: int,
    db: Session = Depends(get_db),
):
    """Delete a device if no restricting foreign-key records block removal.

    Args:
        device_id: Target device primary key.
        db: Injected SQLAlchemy database session.

    Returns:
        dict: Confirmation message.

    Raises:
        HTTPException: 404 if not found, 409 if dependent records block
            deletion, or 500 on database error.
    """
    device = get_or_404(db, Device, device_id, "Device")

    db.delete(device)
    commit_or_raise(
        db,
        "Cannot delete this device because related records exist.",
    )

    return {"message": "Device deleted successfully."}


# ============================================================
# LOCATIONS
# ============================================================

@app.get("/api/db/locations")
def get_database_locations(db: Session = Depends(get_db)):
    """List all locations ordered by ascending ID.

    Args:
        db: Injected SQLAlchemy database session.

    Returns:
        list[Location]: All `Location` ORM records.
    """
    statement = select(Location).order_by(Location.id.asc())
    return db.scalars(statement).all()


@app.get("/api/db/locations/{location_id}")
def get_database_location(
    location_id: int,
    db: Session = Depends(get_db),
):
    """Fetch a single location by ID.

    Args:
        location_id: Target location primary key.
        db: Injected SQLAlchemy database session.

    Returns:
        Location: Matching location record.

    Raises:
        HTTPException: 422 for invalid ID or 404 if not found.
    """
    return get_or_404(db, Location, location_id, "Location")


@app.post("/api/db/locations", status_code=201)
def create_database_location(
    location: LocationCreate,
    db: Session = Depends(get_db),
):
    """Create a new physical location record.

    Args:
        location: Validated location creation payload.
        db: Injected SQLAlchemy database session.

    Returns:
        Location: Newly persisted and refreshed location record.

    Raises:
        HTTPException: 409 on integrity conflict or 500 on database error.
    """
    new_location = Location(
        building_name=location.building_name.strip(),
        address=location.address.strip(),
    )

    db.add(new_location)
    commit_or_raise(db)
    db.refresh(new_location)

    return new_location


@app.put("/api/db/locations/{location_id}")
def update_database_location(
    location_id: int,
    location_update: LocationUpdate,
    db: Session = Depends(get_db),
):
    """Replace all fields of an existing location.

    Args:
        location_id: Target location primary key.
        location_update: Full replacement payload.
        db: Injected SQLAlchemy database session.

    Returns:
        Location: Updated and refreshed location record.

    Raises:
        HTTPException: 404 if not found, or 409/500 on commit failure.
    """
    location = get_or_404(db, Location, location_id, "Location")

    location.building_name = location_update.building_name.strip()
    location.address = location_update.address.strip()

    commit_or_raise(db)
    db.refresh(location)

    return location


@app.patch("/api/db/locations/{location_id}")
def patch_database_location(
    location_id: int,
    location_patch: LocationPatch,
    db: Session = Depends(get_db),
):
    """Partially update an existing location with only provided fields.

    Args:
        location_id: Target location primary key.
        location_patch: Partial update payload.
        db: Injected SQLAlchemy database session.

    Returns:
        Location: Updated and refreshed location record.

    Raises:
        HTTPException: 422 if empty, 404 if not found, or 409/500 on commit.
    """
    location = get_or_404(db, Location, location_id, "Location")

    updates = location_patch.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=422,
            detail="At least one field must be provided.",
        )

    for field, value in updates.items():
        setattr(location, field, value.strip())

    commit_or_raise(db)
    db.refresh(location)

    return location


@app.delete("/api/db/locations/{location_id}")
def delete_database_location(
    location_id: int,
    db: Session = Depends(get_db),
):
    """Delete a location if no devices still reference it.

    Args:
        location_id: Target location primary key.
        db: Injected SQLAlchemy database session.

    Returns:
        dict: Confirmation message.

    Raises:
        HTTPException: 404 if not found, 409 if devices reference it, or 500.
    """
    location = get_or_404(db, Location, location_id, "Location")

    db.delete(location)
    commit_or_raise(
        db,
        "Cannot delete this location because related devices exist.",
    )

    return {"message": "Location deleted successfully."}


# ============================================================
# NETWORK INTERFACES
# ============================================================

@app.get("/api/db/network_interfaces")
def get_database_network_interfaces(
    device_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    """List network interfaces, optionally filtered by owning device ID.

    Args:
        device_id: Optional positive device primary key filter.
        db: Injected SQLAlchemy database session.

    Returns:
        list[NetworkInterface]: Matching interface records ordered by ID.
    """
    statement = select(NetworkInterface)

    if device_id is not None:
        statement = statement.where(
            NetworkInterface.device_id == device_id
        )

    statement = statement.order_by(NetworkInterface.id.asc())

    return db.scalars(statement).all()


@app.get("/api/db/network_interfaces/{interface_id}")
def get_database_network_interface(
    interface_id: int,
    db: Session = Depends(get_db),
):
    """Fetch a single network interface by ID.

    Args:
        interface_id: Target network interface primary key.
        db: Injected SQLAlchemy database session.

    Returns:
        NetworkInterface: Matching interface record.

    Raises:
        HTTPException: 422 for invalid ID or 404 if not found.
    """
    return get_or_404(
        db,
        NetworkInterface,
        interface_id,
        "Network interface",
    )


@app.post("/api/db/network_interfaces", status_code=201)
def create_database_network_interface(
    interface: NetworkInterfaceCreate,
    db: Session = Depends(get_db),
):
    """Create a network interface attached to an existing device.

    Args:
        interface: Validated interface creation payload.
        db: Injected SQLAlchemy database session.

    Returns:
        NetworkInterface: Newly persisted and refreshed interface record.

    Raises:
        HTTPException: 404 if `device_id` does not exist, or 409/500 on commit.
    """
    if db.get(Device, interface.device_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found.",
        )

    new_interface = NetworkInterface(
        interface_name=interface.interface_name.strip(),
        ip_address=(
            str(interface.ip_address)
            if interface.ip_address is not None
            else None
        ),
        mac_address=interface.mac_address,
        interface_status=interface.interface_status,
        device_id=interface.device_id,
    )

    db.add(new_interface)
    commit_or_raise(db)
    db.refresh(new_interface)

    return new_interface


@app.put("/api/db/network_interfaces/{interface_id}")
def update_database_network_interface(
    interface_id: int,
    interface_update: NetworkInterfaceUpdate,
    db: Session = Depends(get_db),
):
    """Replace all fields of an existing network interface.

    Args:
        interface_id: Target network interface primary key.
        interface_update: Full replacement payload.
        db: Injected SQLAlchemy database session.

    Returns:
        NetworkInterface: Updated and refreshed interface record.

    Raises:
        HTTPException: 404 if interface or target device does not exist, or
            409/500 on commit failure.
    """
    interface = get_or_404(
        db,
        NetworkInterface,
        interface_id,
        "Network interface",
    )

    if db.get(Device, interface_update.device_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found.",
        )

    updates = serialize_interface_updates(
        interface_update.model_dump()
    )

    for field, value in updates.items():
        if isinstance(value, str) and field == "interface_name":
            value = value.strip()

        setattr(interface, field, value)

    commit_or_raise(db)
    db.refresh(interface)

    return interface


@app.patch("/api/db/network_interfaces/{interface_id}")
def patch_database_network_interface(
    interface_id: int,
    interface_patch: NetworkInterfacePatch,
    db: Session = Depends(get_db),
):
    """Partially update an existing network interface.

    Args:
        interface_id: Target network interface primary key.
        interface_patch: Partial update payload.
        db: Injected SQLAlchemy database session.

    Returns:
        NetworkInterface: Updated and refreshed interface record.

    Raises:
        HTTPException: 422 if empty, 404 if interface or target device does
            not exist, or 409/500 on commit failure.
    """
    interface = get_or_404(
        db,
        NetworkInterface,
        interface_id,
        "Network interface",
    )

    updates = interface_patch.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=422,
            detail="At least one field must be provided.",
        )

    if "device_id" in updates:
        if db.get(Device, updates["device_id"]) is None:
            raise HTTPException(
                status_code=404,
                detail="Device not found.",
            )

    updates = serialize_interface_updates(updates)

    for field, value in updates.items():
        if isinstance(value, str) and field == "interface_name":
            value = value.strip()

        setattr(interface, field, value)

    commit_or_raise(db)
    db.refresh(interface)

    return interface


@app.delete("/api/db/network_interfaces/{interface_id}")
def delete_database_network_interface(
    interface_id: int,
    db: Session = Depends(get_db),
):
    """Delete a network interface by ID.

    Args:
        interface_id: Target network interface primary key.
        db: Injected SQLAlchemy database session.

    Returns:
        dict: Confirmation message.

    Raises:
        HTTPException: 404 if not found, or 409/500 on commit failure.
    """
    interface = get_or_404(
        db,
        NetworkInterface,
        interface_id,
        "Network interface",
    )

    db.delete(interface)
    commit_or_raise(db)

    return {"message": "Network interface deleted successfully."}


# ============================================================
# MONITORING
# ============================================================

@app.post(
    "/api/monitoring/checks",
    status_code=201,
    response_model=MonitoringCheckResult,
)
def submit_monitoring_check(
    check: MonitoringCheckCreate,
    db: Session = Depends(get_db),
):
    """Save a monitoring observation and update device status.

    Device row locking serializes monitoring updates for the
    same device when supported by the database. Out-of-order (older)
    measurements are still persisted to history but do not overwrite newer
    `DeviceCurrentStatus` state or trigger incident transitions.

    Args:
        check: Ping check observation and reported device status.
        db: Injected SQLAlchemy database session.

    Returns:
        MonitoringCheckResult: Persisted `PingMeasurement` and current
            `DeviceCurrentStatus`.

    Raises:
        HTTPException: 404 if device does not exist, 409 on constraint
            conflict, or 500 on database error.
    """

    # Acquire a pessimistic row lock on the device to prevent race conditions
    # in consecutive_failures counts and incident creation under concurrency.
    device = db.scalar(
        select(Device)
        .where(Device.id == check.device_id)
        .with_for_update()
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found.",
        )

    measured_at = (
        to_naive_utc(check.measured_at)
        or utc_now_naive()
    )

    normalized_status = "unreachable" if check.status == "offline" else check.status
    current_status = db.get(
        DeviceCurrentStatus,
        check.device_id,
    )

    # Historical observations are always recorded.
    measurement = PingMeasurement(
        device_id=check.device_id,
        measured_at=measured_at,
        packets_sent=check.packets_sent,
        packets_received=check.packets_received,
        avg_rtt_ms=check.avg_rtt_ms,
        check_status=normalized_status,
        error=check.error,
    )

    db.add(measurement)

    # An older measurement must not overwrite newer current state.
    stale_measurement = (
        current_status is not None
        and current_status.last_checked is not None
        and measured_at < current_status.last_checked
    )

    if not stale_measurement:

        if current_status is None:
            # First observation for this device: initialize current status row.
            current_status = DeviceCurrentStatus(
                device_id=check.device_id,
                status=normalized_status,
                last_checked=measured_at,
                response_time_ms=check.avg_rtt_ms,
                consecutive_failures=(
                    1 if normalized_status == "unreachable" else 0
                ),
            )

            db.add(current_status)

        else:
            # Advance status snapshot and streak counter.
            current_status.status = normalized_status
            current_status.last_checked = measured_at
            current_status.response_time_ms = check.avg_rtt_ms

            if check.status == "online":
                current_status.consecutive_failures = 0

            elif normalized_status == "unreachable":
                current_status.consecutive_failures += 1
            else:
                current_status.consecutive_failures = 0

        # Open an incident once offline checks reach FAILURE_THRESHOLD, if none
        # is already open or actively being monitored for this device.
        if normalized_status == "unreachable":
            if current_status.consecutive_failures >= FAILURE_THRESHOLD:

                active_incident = db.scalar(
                    select(Incident)
                    .join(Incident.devices)
                    .where(
                        Device.id == check.device_id,
                        Incident.status.in_(["open", "monitoring"]),
                    )
                    .limit(1)
                )

                if active_incident is None:
                    incident = Incident(
                        incident_type="Device Unreachable",
                        severity="high",
                        status="open",
                        first_detected=measured_at,
                    )

                    incident.devices.append(device)
                    db.add(incident)

        # Transition the most recent open incident to "monitoring" on recovery
        # and stamp recovered_at the first time recovery is observed.
        elif check.status == "online":

            active_incident = db.scalar(
                select(Incident)
                .join(Incident.devices)
                .where(
                    Device.id == check.device_id,
                    Incident.status == "open",
                )
                .order_by(Incident.first_detected.desc())
                .limit(1)
            )

            if active_incident is not None:
                active_incident.status = "monitoring"

                if active_incident.recovered_at is None:
                    active_incident.recovered_at = measured_at

    try:
        db.commit()
        db.refresh(measurement)
        db.refresh(current_status)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Monitoring data conflicts with database constraints.",
        )

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to save monitoring data.",
        )

    return MonitoringCheckResult(
        measurement=measurement,
        current_status=current_status,
    )


@app.get(
    "/api/db/devices/{device_id}/status",
    response_model=DeviceCurrentStatusResponse,
)
def get_database_device_status(
    device_id: int,
    db: Session = Depends(get_db),
):
    """Retrieve the latest monitoring status snapshot for a single device.

    Args:
        device_id: Target device primary key.
        db: Injected SQLAlchemy database session.

    Returns:
        DeviceCurrentStatus: Current status row for the device.

    Raises:
        HTTPException: 404 if the device does not exist or has never been
            monitored.
    """
    get_or_404(db, Device, device_id, "Device")

    status = db.get(DeviceCurrentStatus, device_id)

    if status is None:
        raise HTTPException(
            status_code=404,
            detail="No monitoring status recorded for this device.",
        )

    return status


@app.get(
    "/api/db/status",
    response_model=list[DeviceCurrentStatusResponse],
)
def get_database_statuses(
    status: DeviceStatusLiteral | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """List paginated device monitoring statuses with optional status filter.

    Args:
        status: Optional status literal filter (e.g., `"online"`, `"offline"`).
        limit: Maximum number of records to return (1..500).
        offset: Number of records to skip before returning results.
        db: Injected SQLAlchemy database session.

    Returns:
        list[DeviceCurrentStatus]: Paginated status rows ordered by `device_id`.
    """
    statement = select(DeviceCurrentStatus)

    if status is not None:
        statement = statement.where(
            DeviceCurrentStatus.status == status
        )

    statement = (
        statement
        .order_by(DeviceCurrentStatus.device_id.asc())
        .limit(limit)
        .offset(offset)
    )

    return db.scalars(statement).all()


@app.get(
    "/api/db/devices/{device_id}/measurements",
    response_model=list[PingMeasurementResponse],
)
def get_database_device_measurements(
    device_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Retrieve paginated ping measurements for a specific device.

    Args:
        device_id: Target device primary key.
        limit: Maximum number of measurements to return (1..500).
        offset: Number of measurements to skip before returning results.
        db: Injected SQLAlchemy database session.

    Returns:
        list[PingMeasurement]: Measurements ordered newest-first.

    Raises:
        HTTPException: 422 for invalid ID or 404 if device does not exist.
    """
    get_or_404(db, Device, device_id, "Device")

    statement = (
        select(PingMeasurement)
        .where(PingMeasurement.device_id == device_id)
        .order_by(
            PingMeasurement.measured_at.desc(),
            PingMeasurement.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return db.scalars(statement).all()


@app.get(
    "/api/db/measurements",
    response_model=list[PingMeasurementResponse],
)
def get_database_measurements(
    device_id: int | None = Query(default=None, gt=0),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Query ping measurements across devices with time-window filtering.

    Args:
        device_id: Optional positive device ID filter.
        since: Optional inclusive start timestamp (normalized to naive UTC).
        until: Optional inclusive end timestamp (normalized to naive UTC).
        limit: Maximum number of measurements to return (1..500).
        offset: Number of measurements to skip before returning results.
        db: Injected SQLAlchemy database session.

    Returns:
        list[PingMeasurement]: Matching measurements ordered newest-first.

    Raises:
        HTTPException: 422 if `since` is later than `until`.
    """
    validate_date_range(since, until)

    statement = select(PingMeasurement)

    if device_id is not None:
        statement = statement.where(
            PingMeasurement.device_id == device_id
        )

    if since is not None:
        statement = statement.where(
            PingMeasurement.measured_at >= to_naive_utc(since)
        )

    if until is not None:
        statement = statement.where(
            PingMeasurement.measured_at <= to_naive_utc(until)
        )

    statement = (
        statement
        .order_by(
            PingMeasurement.measured_at.desc(),
            PingMeasurement.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return db.scalars(statement).all()


# ============================================================
# INCIDENTS
# ============================================================

@app.post(
    "/api/db/incidents",
    status_code=201,
    response_model=IncidentResponse,
)
def create_database_incident(
    incident: IncidentCreate,
    db: Session = Depends(get_db),
):
    """Create an incident record and link zero or more existing devices.

    Deduplicates `device_ids` and verifies all referenced devices exist before
    persisting the incident.

    Args:
        incident: Validated incident creation payload.
        db: Injected SQLAlchemy database session.

    Returns:
        dict: Serialized incident payload matching `IncidentResponse`.

    Raises:
        HTTPException: 404 if any referenced device ID is missing, or 409/500
            on database commit failure.
    """
    device_ids = set(incident.device_ids)

    if device_ids:
        devices = db.scalars(
            select(Device).where(Device.id.in_(device_ids))
        ).all()

        if len(devices) != len(device_ids):
            raise HTTPException(
                status_code=404,
                detail="One or more specified devices were not found.",
            )
    else:
        devices = []

    new_incident = Incident(
        incident_type=incident.incident_type.strip(),
        severity=incident.severity,
        status=incident.status,
        first_detected=(
            to_naive_utc(incident.first_detected)
            or utc_now_naive()
        ),
        recovered_at=to_naive_utc(incident.recovered_at),
        resolved_at=to_naive_utc(incident.resolved_at),
    )

    new_incident.devices = devices

    db.add(new_incident)
    commit_or_raise(db)
    db.refresh(new_incident)

    return incident_payload(new_incident)


@app.get(
    "/api/db/incidents",
    response_model=list[IncidentResponse],
)
def get_database_incidents(
    status: str | None = Query(
        default=None,
        pattern="^(open|monitoring|resolved)$",
    ),
    severity: str | None = Query(
        default=None,
        pattern="^(low|medium|high|critical)$",
    ),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """List paginated incidents filtered by optional status and severity.

    Args:
        status: Optional incident lifecycle state (`open`, `monitoring`,
            `resolved`).
        severity: Optional severity level (`low`, `medium`, `high`,
            `critical`).
        limit: Maximum number of incidents to return (1..500).
        offset: Number of incidents to skip before returning results.
        db: Injected SQLAlchemy database session.

    Returns:
        list[dict]: Serialized incidents ordered newest-first.
    """
    statement = select(Incident)

    if status is not None:
        statement = statement.where(Incident.status == status)

    if severity is not None:
        statement = statement.where(Incident.severity == severity)

    statement = (
        statement
        .order_by(
            Incident.first_detected.desc(),
            Incident.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    incidents = db.scalars(statement).all()

    return [incident_payload(item) for item in incidents]


@app.get(
    "/api/db/incidents/{incident_id}",
    response_model=IncidentResponse,
)
def get_database_incident(
    incident_id: int,
    db: Session = Depends(get_db),
):
    """Fetch a single incident by ID along with its linked device IDs.

    Args:
        incident_id: Target incident primary key.
        db: Injected SQLAlchemy database session.

    Returns:
        dict: Serialized incident payload.

    Raises:
        HTTPException: 422 for invalid ID or 404 if not found.
    """
    incident = get_or_404(
        db,
        Incident,
        incident_id,
        "Incident",
    )

    return incident_payload(incident)


@app.patch(
    "/api/db/incidents/{incident_id}",
    response_model=IncidentResponse,
)
def patch_database_incident(
    incident_id: int,
    incident_update: IncidentPatch,
    db: Session = Depends(get_db),
):
    """Partially update an incident and enforce timestamp ordering invariants.

    Ensures neither `recovered_at` nor `resolved_at` precedes the effective
    `first_detected` timestamp.

    Args:
        incident_id: Target incident primary key.
        incident_update: Partial incident update payload.
        db: Injected SQLAlchemy database session.

    Returns:
        dict: Serialized updated incident payload.

    Raises:
        HTTPException: 422 if empty or if timestamp ordering is invalid, 404
            if not found, or 409/500 on database commit failure.
    """
    incident = get_or_404(
        db,
        Incident,
        incident_id,
        "Incident",
    )

    updates = incident_update.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=422,
            detail="At least one field must be provided.",
        )

    for field in (
        "first_detected",
        "recovered_at",
        "resolved_at",
    ):
        if field in updates:
            updates[field] = to_naive_utc(updates[field])

    proposed_first = updates.get(
        "first_detected",
        incident.first_detected,
    )

    proposed_recovered = updates.get(
        "recovered_at",
        incident.recovered_at,
    )

    proposed_resolved = updates.get(
        "resolved_at",
        incident.resolved_at,
    )

    if proposed_recovered and proposed_recovered < proposed_first:
        raise HTTPException(
            status_code=422,
            detail="recovered_at cannot precede first_detected.",
        )

    if proposed_resolved and proposed_resolved < proposed_first:
        raise HTTPException(
            status_code=422,
            detail="resolved_at cannot precede first_detected.",
        )

    for field, value in updates.items():
        if isinstance(value, str) and field == "incident_type":
            value = value.strip()

        setattr(incident, field, value)

    commit_or_raise(db)
    db.refresh(incident)

    return incident_payload(incident)


@app.delete("/api/db/incidents/{incident_id}")
def delete_database_incident(
    incident_id: int,
    db: Session = Depends(get_db),
):
    """Delete an incident record by ID.

    Args:
        incident_id: Target incident primary key.
        db: Injected SQLAlchemy database session.

    Returns:
        dict: Confirmation message.

    Raises:
        HTTPException: 404 if not found, or 409/500 on commit failure.
    """
    incident = get_or_404(
        db,
        Incident,
        incident_id,
        "Incident",
    )

    db.delete(incident)
    commit_or_raise(db)

    return {"message": "Incident deleted successfully."}


# ============================================================
# RIPE ATLAS
# ============================================================

@app.get(
    "/api/ripe/measurements",
    response_model=list[RipeMeasurementResponse],
)
def get_ripe_measurements(db: Session = Depends(get_db)):
    """List all imported RIPE Atlas measurements ordered by measurement ID.

    Args:
        db: Injected SQLAlchemy database session.

    Returns:
        list[RipeMeasurement]: All `RipeMeasurement` records.
    """
    statement = select(RipeMeasurement).order_by(
        RipeMeasurement.msm_id.asc()
    )

    return db.scalars(statement).all()


@app.get(
    "/api/ripe/probes",
    response_model=list[RipeProbeResponse],
)
def get_ripe_probes(db: Session = Depends(get_db)):
    """List all known RIPE Atlas probes ordered by probe ID.

    Args:
        db: Injected SQLAlchemy database session.

    Returns:
        list[RipeProbe]: All `RipeProbe` records.
    """
    statement = select(RipeProbe).order_by(
        RipeProbe.probe_id.asc()
    )

    return db.scalars(statement).all()


@app.get(
    "/api/ripe/ping_results",
    response_model=list[RipePingResultResponse],
)
def get_ripe_ping_results(
    msm_id: int | None = Query(default=None, gt=0),
    probe_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Query paginated RIPE Atlas ping results with optional filters.

    Args:
        msm_id: Optional RIPE measurement ID filter.
        probe_id: Optional RIPE probe ID filter.
        limit: Maximum number of results to return (1..500).
        offset: Number of results to skip before returning results.
        db: Injected SQLAlchemy database session.

    Returns:
        list[RipePingResult]: Matching ping results ordered newest-first.
    """
    statement = select(RipePingResult)

    if msm_id is not None:
        statement = statement.where(
            RipePingResult.msm_id == msm_id
        )

    if probe_id is not None:
        statement = statement.where(
            RipePingResult.probe_id == probe_id
        )

    statement = (
        statement
        .order_by(
            RipePingResult.measured_at.desc(),
            RipePingResult.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return db.scalars(statement).all()


@app.post(
    "/api/ripe/import",
    status_code=201,
    response_model=RipeImportSummary,
)
@limiter.limit("5/minute")
def import_ripe_measurement_data(
    request: Request,
    import_request: RipeImportRequest,
    db: Session = Depends(get_db),
):
    """Upsert a RIPE measurement and import its probes and ping results.

    Enforces payload size limits and rejects duplicate `(probe_id, measured_at)`
    pairs within a single request before mutating the database.

    Args:
        import_request: Measurement metadata and list of ping results.
        db: Injected SQLAlchemy database session.

    Returns:
        RipeImportSummary: Counts of upserted probes and inserted results.

    Raises:
        HTTPException: 413 if result count exceeds `MAX_RIPE_RESULTS`, 422 on
            duplicate probe/timestamp pairs, 409 on database conflicts, or 500
            on unexpected database errors.
    """
    if len(import_request.results) > MAX_RIPE_RESULTS:
        raise HTTPException(
            status_code=413,
            detail="Too many RIPE results in one request.",
        )

    measurement_data = import_request.measurement.model_dump()

    measurement = db.get(
        RipeMeasurement,
        measurement_data["msm_id"],
    )

    # Insert or update measurement metadata before attaching child results.
    if measurement is None:
        measurement = RipeMeasurement(**measurement_data)
        db.add(measurement)
    else:
        for field, value in measurement_data.items():
            setattr(measurement, field, value)

    # Reject duplicate probe/time pairs inside a single request.
    seen_results = set()

    for result_data in import_request.results:
        key = (
            result_data.probe_id,
            result_data.measured_at,
        )

        if key in seen_results:
            raise HTTPException(
                status_code=422,
                detail="Duplicate probe/timestamp in RIPE import.",
            )

        seen_results.add(key)

    probes_upserted = 0
    results_inserted = 0

    try:
        for result_data in import_request.results:

            probe = db.get(
                RipeProbe,
                result_data.probe_id,
            )

            # Create new probe records or refresh address_family when provided.
            if probe is None:
                probe = RipeProbe(
                    probe_id=result_data.probe_id,
                    address_family=result_data.address_family,
                )

                db.add(probe)
                probes_upserted += 1

            elif result_data.address_family is not None:
                probe.address_family = result_data.address_family

            result = RipePingResult(
                msm_id=measurement.msm_id,
                probe_id=result_data.probe_id,
                measured_at=result_data.measured_at,
                packets_sent=result_data.packets_sent,
                packets_received=result_data.packets_received,
                avg_rtt_ms=result_data.avg_rtt_ms,
                min_rtt_ms=result_data.min_rtt_ms,
                max_rtt_ms=result_data.max_rtt_ms,
            )

            db.add(result)
            results_inserted += 1

        db.commit()

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="RIPE import conflicts with existing database records.",
        )

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to import RIPE measurement data.",
        )

from app.api.operations import router as operations_router
app.include_router(operations_router, prefix="/api/ops", tags=["Operations"])
