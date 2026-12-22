
from datetime import datetime, timezone
from decimal import Decimal
from ipaddress import ip_address
from math import isfinite
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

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


# ============================================================
# APPLICATION CONFIGURATION
# ============================================================

app = FastAPI(
    title="NetOps API",
    description="IT Infrastructure and Network Operations Platform",
    version="0.2.0",
)

FAILURE_THRESHOLD = 3
MAX_DATASET_RECORDS = 10_000
MAX_RIPE_RESULTS = 50_000


# ============================================================
# SHARED HELPERS
# ============================================================

def utc_now_naive() -> datetime:
    """
    Return current UTC time without timezone information.

    Existing operational tables use PostgreSQL TIMESTAMP
    WITHOUT TIME ZONE.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_naive_utc(value: datetime | None) -> datetime | None:
    """Normalize datetime values to naive UTC."""
    if value is None:
        return None

    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    return value


def commit_or_raise(
    db: Session,
    detail: str = "Database integrity constraint violated.",
) -> None:
    """Commit a transaction and safely handle database errors."""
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
    """Retrieve a database record or return HTTP 404."""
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
    """Ensure query date ranges are valid."""
    if since is not None and until is not None:
        if to_naive_utc(since) > to_naive_utc(until):
            raise HTTPException(
                status_code=422,
                detail="'since' cannot be later than 'until'.",
            )


def serialize_interface_updates(payload: dict) -> dict:
    """Convert IP address values into strings for ORM assignment."""
    result = dict(payload)

    if result.get("ip_address") is not None:
        result["ip_address"] = str(result["ip_address"])

    return result


def clean_json_value(value: Any) -> Any:
    """
    Recursively normalize JSON-compatible values.

    Non-finite floating-point values become None.
    Unsupported Python objects are rejected.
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
    """Serialize an incident and its associated device IDs."""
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
    return {
        "message": "Welcome to NetOps",
        "version": app.version,
    }


@app.get("/health")
def health_check():
    """Application liveness check."""
    return {"status": "healthy"}


@app.get("/health/database")
def database_health(db: Session = Depends(get_db)):
    """Check whether PostgreSQL can execute a simple query."""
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
    statement = select(Device).order_by(Device.id.asc())
    return db.scalars(statement).all()


@app.get("/api/db/devices/{device_id}")
def get_database_device(
    device_id: int,
    db: Session = Depends(get_db),
):
    return get_or_404(db, Device, device_id, "Device")


@app.post("/api/db/devices", status_code=201)
def create_database_device(
    device: DeviceCreate,
    db: Session = Depends(get_db),
):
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
    device = get_or_404(db, Device, device_id, "Device")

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
    statement = select(Location).order_by(Location.id.asc())
    return db.scalars(statement).all()


@app.get("/api/db/locations/{location_id}")
def get_database_location(
    location_id: int,
    db: Session = Depends(get_db),
):
    return get_or_404(db, Location, location_id, "Location")


@app.post("/api/db/locations", status_code=201)
def create_database_location(
    location: LocationCreate,
    db: Session = Depends(get_db),
):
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
    """
    Save a monitoring observation and update device status.

    Device row locking serializes monitoring updates for the
    same device when supported by the database.
    """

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
            current_status = DeviceCurrentStatus(
                device_id=check.device_id,
                status=check.status,
                last_checked=measured_at,
                response_time_ms=check.avg_rtt_ms,
                consecutive_failures=(
                    1 if check.status == "offline" else 0
                ),
            )

            db.add(current_status)

        else:
            current_status.status = check.status
            current_status.last_checked = measured_at
            current_status.response_time_ms = check.avg_rtt_ms

            if check.status == "online":
                current_status.consecutive_failures = 0

            elif check.status == "offline":
                current_status.consecutive_failures += 1

        if check.status == "offline":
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
    statement = select(RipeMeasurement).order_by(
        RipeMeasurement.msm_id.asc()
    )

    return db.scalars(statement).all()


@app.get(
    "/api/ripe/probes",
    response_model=list[RipeProbeResponse],
)
def get_ripe_probes(db: Session = Depends(get_db)):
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
def import_ripe_measurement_data(
    import_request: RipeImportRequest,
    db: Session = Depends(get_db),
):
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
            detail="RIPE import failed.",
        )

    return RipeImportSummary(
        msm_id=measurement.msm_id,
        probes_upserted=probes_upserted,
        results_inserted=results_inserted,
    )


# ============================================================
# CIC-IDS2017 DATASETS
# ============================================================

@app.post(
    "/api/datasets/imports",
    status_code=201,
    response_model=DatasetImportResponse,
)
def start_dataset_import(
    payload: DatasetImportCreate,
    db: Session = Depends(get_db),
):
    if len(payload.records) > MAX_DATASET_RECORDS:
        raise HTTPException(
            status_code=413,
            detail="Dataset import exceeds the maximum record limit.",
        )

    if payload.fail_on_empty and not payload.records:
        raise HTTPException(
            status_code=422,
            detail="Empty dataset imports are not permitted.",
        )

    if not payload.filename.strip():
        raise HTTPException(
            status_code=422,
            detail="Filename cannot be empty.",
        )

    batch = DatasetImport(
        filename=payload.filename.strip(),
        import_status="processing",
        record_count=0,
    )

    try:
        db.add(batch)
        db.flush()

        flow_rows = []

        for record in payload.records:

            cleaned_features = clean_json_value(
                record.features
            )

            flow_rows.append(
                CicFlowRecord(
                    import_id=batch.id,
                    label=record.label.strip(),
                    features=cleaned_features,
                )
            )

        if flow_rows:
            db.add_all(flow_rows)

        batch.record_count = len(flow_rows)
        batch.import_status = "completed"

        db.commit()
        db.refresh(batch)

    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        )

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Dataset import conflicts with database constraints.",
        )

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Dataset import failed.",
        )

    return batch


@app.get(
    "/api/datasets/imports",
    response_model=list[DatasetImportResponse],
)
def list_dataset_imports(
    status: ImportStatus | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    statement = select(DatasetImport)

    if status is not None:
        statement = statement.where(
            DatasetImport.import_status == status
        )

    statement = (
        statement
        .order_by(
            DatasetImport.imported_at.desc(),
            DatasetImport.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return db.scalars(statement).all()


@app.get(
    "/api/datasets/imports/{import_id}",
    response_model=DatasetImportResponse,
)
def get_dataset_import(
    import_id: int,
    db: Session = Depends(get_db),
):
    return get_or_404(
        db,
        DatasetImport,
        import_id,
        "Dataset import",
    )


@app.get(
    "/api/datasets/flows",
    response_model=list[CicFlowRecordResponse],
)
def query_dataset_flows(
    import_id: int | None = Query(default=None, gt=0),
    label: str | None = Query(default=None, min_length=1, max_length=100),
    feature_key: str | None = Query(default=None, min_length=1, max_length=150),
    feature_value: str | None = Query(default=None, max_length=500),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    if (feature_key is None) != (feature_value is None):
        raise HTTPException(
            status_code=422,
            detail="feature_key and feature_value must be supplied together.",
        )

    statement = select(CicFlowRecord)

    if import_id is not None:
        statement = statement.where(
            CicFlowRecord.import_id == import_id
        )

    if label is not None:
        statement = statement.where(
            CicFlowRecord.label == label.strip()
        )

    if feature_key is not None:
        statement = statement.where(
            func.jsonb_extract_path_text(
                CicFlowRecord.features,
                feature_key,
            ) == feature_value
        )

    statement = (
        statement
        .order_by(CicFlowRecord.id.desc())
        .limit(limit)
        .offset(offset)
    )

    return db.scalars(statement).all()


@app.get(
    "/api/datasets/flows/{flow_id}",
    response_model=CicFlowRecordResponse,
)
def get_dataset_flow(
    flow_id: int,
    db: Session = Depends(get_db),
):
    return get_or_404(
        db,
        CicFlowRecord,
        flow_id,
        "Flow record",
    )
