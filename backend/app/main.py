from datetime import datetime, timezone
from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from typing import Literal
DeviceStatusLiteral = Literal["online", "offline", "unknown"]
from app.core.database import get_db
from app.models import (
    Device,
    DeviceCurrentStatus,
    Location,
    NetworkInterface,
    PingMeasurement,
    Incident,
    RipeMeasurement,
    RipeProbe,
    RipePingResult,

)
from app.schemas.device import DeviceCreate, DevicePatch, DeviceUpdate
from app.schemas.location import LocationCreate, LocationPatch, LocationUpdate
from app.schemas.monitoring import (
    DeviceCurrentStatusResponse,
    MonitoringCheckCreate,
    DeviceStatusLiteral,
    MonitoringCheckResult,
    PingMeasurementResponse,

)
from app.schemas.network_interface import (
    NetworkInterfaceCreate,
    NetworkInterfacePatch,
    NetworkInterfaceUpdate,
)
from app.schemas.incident import(IncidentCreate, 
    IncidentResponse,
    IncidentPatch,
    )
from app.schemas.ripe import (
    RipeMeasurementResponse,
    RipeMeasurementImport,
    RipeProbeResponse,
    RipeImportRequest,
    RipePingResultResponse,
    RipePingResultImport,
    RipeImportSummary,
)

app = FastAPI(
    title="NetOps API",
    description="IT Infrastructure and Network Operations Platform",
    version="0.1.0",
)


def _to_naive_utc(dt: datetime | None) -> datetime | None:
    """Normalize timezone-aware datetimes to naive UTC for PostgreSQL."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _serialize_interface_updates(payload: dict) -> dict:
    """Convert Pydantic IP address objects to strings for ORM assignment."""
    serialized = dict(payload)
    if "ip_address" in serialized and serialized["ip_address"] is not None:
        serialized["ip_address"] = str(serialized["ip_address"])
    return serialized


@app.get("/")
def root():
    """Return a welcome message to verify the NetOps API is reachable.

    Intended for quick manual smoke checks and top-level routing verification
    before querying versioned `/api/db/*` resources.

    Returns:
        dict[str, str]: A simple greeting payload confirming service reachability.
    """
    return {"message": "Welcome to NetOps"}


@app.get("/health")
def health_check():
    """Return a lightweight liveness indicator for probes and load balancers.

    Does not touch PostgreSQL or downstream dependencies so container health
    checks remain fast and decoupled from transient query latency.

    Returns:
        dict[str, str]: Health status payload (`{"status": "healthy"}`).
    """
    return {"status": "healthy"}


# --------------------------------------------------
# PostgreSQL-backed endpoints
# --------------------------------------------------
# Device API endpoints for CRUD operations on the `Device` model,
# interacting with the PostgreSQL database.

@app.get("/api/db/devices")
def get_database_devices(db: Session = Depends(get_db)):
    """Retrieve all managed devices currently stored in PostgreSQL."""
    statement = select(Device)
    return db.scalars(statement).all()


@app.get("/api/db/devices/{device_id}")
def get_database_device(device_id: int, db: Session = Depends(get_db)):
    """Retrieve a single device record from PostgreSQL by primary key."""
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@app.post("/api/db/devices", status_code=201)
def create_database_device(
    device: DeviceCreate,
    db: Session = Depends(get_db),
):
    """Create and persist a new device in PostgreSQL."""
    new_device = Device(
        name=device.name,
        device_type=device.device_type,
        location_id=device.location_id,
        operating_system=device.operating_system,
    )

    try:
        db.add(new_device)
        db.commit()
        db.refresh(new_device)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Invalid location_id. The specified location does not exist.",
        )

    return new_device


@app.put("/api/db/devices/{device_id}")
def update_database_device(
    device_id: int,
    device_update: DeviceUpdate,
    db: Session = Depends(get_db),
):
    """Replace all mutable fields of an existing device in PostgreSQL."""
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    try:
        for field, value in device_update.model_dump().items():
            setattr(device, field, value)
        db.commit()
        db.refresh(device)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Invalid location_id. The specified location does not exist.",
        )

    return device


@app.patch("/api/db/devices/{device_id}")
def patch_database_device(
    device_id: int,
    device_patch: DevicePatch,
    db: Session = Depends(get_db),
):
    """Partially update an existing device in PostgreSQL."""
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    updates = device_patch.model_dump(exclude_unset=True)

    try:
        for field, value in updates.items():
            setattr(device, field, value)
        db.commit()
        db.refresh(device)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Invalid location_id. The specified location does not exist.",
        )

    return device


@app.delete("/api/db/devices/{device_id}")
def delete_database_device(device_id: int, db: Session = Depends(get_db)):
    """Delete a device record from PostgreSQL by primary key."""
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    try:
        db.delete(device)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete this device because related records exist.",
        )

    return {"message": "Device deleted successfully"}


# Location API endpoints for CRUD operations on the `Location` model,
# interacting with the PostgreSQL database.

@app.post("/api/db/locations", status_code=201)
def create_database_location(
    location: LocationCreate,
    db: Session = Depends(get_db),
):
    """Create and persist a new physical location in PostgreSQL."""
    new_location = Location(
        building_name=location.building_name,
        address=location.address,
    )

    try:
        db.add(new_location)
        db.commit()
        db.refresh(new_location)
    except Exception:
        db.rollback()
        raise

    return new_location


@app.get("/api/db/locations")
def get_database_locations(db: Session = Depends(get_db)):
    """Retrieve all physical locations currently stored in PostgreSQL."""
    statement = select(Location)
    return db.scalars(statement).all()


@app.get("/api/db/locations/{location_id}")
def get_database_location(location_id: int, db: Session = Depends(get_db)):
    """Retrieve a single location record from PostgreSQL by primary key."""
    location = db.get(Location, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="Location not found")
    return location


@app.put("/api/db/locations/{location_id}")
def update_database_location(
    location_id: int,
    location_update: LocationUpdate,
    db: Session = Depends(get_db),
):
    """Replace all mutable fields of an existing location in PostgreSQL."""
    location = db.get(Location, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="Location not found")

    try:
        for field, value in location_update.model_dump().items():
            setattr(location, field, value)
        db.commit()
        db.refresh(location)
    except Exception:
        db.rollback()
        raise

    return location


@app.delete("/api/db/locations/{location_id}")
def delete_database_location(location_id: int, db: Session = Depends(get_db)):
    """Delete a location record from PostgreSQL by primary key."""
    location = db.get(Location, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="Location not found")

    try:
        db.delete(location)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete this location because related devices exist.",
        )

    return {"message": "Location deleted successfully"}


@app.patch("/api/db/locations/{location_id}")
def patch_database_location(
    location_id: int,
    location_patch: LocationPatch,
    db: Session = Depends(get_db),
):
    """Partially update an existing location in PostgreSQL."""
    location = db.get(Location, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="Location not found")

    updates = location_patch.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=400,
            detail="At least one field must be provided.",
        )

    try:
        for field, value in updates.items():
            setattr(location, field, value)
        db.commit()
        db.refresh(location)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Database integrity constraint violated.",
        )

    return location


# NetworkInterface API endpoints for CRUD operations on the `NetworkInterface`
# model, interacting with the PostgreSQL database.

@app.get("/api/db/network_interfaces")
def get_database_network_interfaces(db: Session = Depends(get_db)):
    """Retrieve all network interfaces currently stored in PostgreSQL."""
    statement = select(NetworkInterface)
    return db.scalars(statement).all()


@app.get("/api/db/network_interfaces/{interface_id}")
def get_database_network_interface(interface_id: int, db: Session = Depends(get_db)):
    """Retrieve a single network interface record from PostgreSQL by primary key."""
    interface = db.get(NetworkInterface, interface_id)
    if interface is None:
        raise HTTPException(status_code=404, detail="Network interface not found")
    return interface


@app.post("/api/db/network_interfaces", status_code=201)
def create_database_network_interface(
    interface: NetworkInterfaceCreate,
    db: Session = Depends(get_db),
):
    """Create and persist a new network interface in PostgreSQL."""
    new_interface = NetworkInterface(
        interface_name=interface.interface_name,
        ip_address=str(interface.ip_address) if interface.ip_address else None,
        mac_address=interface.mac_address,
        interface_status=interface.interface_status,
        device_id=interface.device_id,
    )

    try:
        db.add(new_interface)
        db.commit()
        db.refresh(new_interface)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Invalid device_id. The specified device does not exist.",
        )

    return new_interface


@app.put("/api/db/network_interfaces/{interface_id}")
def update_database_network_interface(
    interface_id: int,
    interface_update: NetworkInterfaceUpdate,
    db: Session = Depends(get_db),
):
    """Replace all mutable fields of an existing network interface in PostgreSQL."""
    interface = db.get(NetworkInterface, interface_id)
    if interface is None:
        raise HTTPException(status_code=404, detail="Network interface not found")

    updates = _serialize_interface_updates(interface_update.model_dump())

    try:
        for field, value in updates.items():
            setattr(interface, field, value)
        db.commit()
        db.refresh(interface)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Invalid device_id. The specified device does not exist.",
        )

    return interface


@app.patch("/api/db/network_interfaces/{interface_id}")
def patch_database_network_interface(
    interface_id: int,
    interface_patch: NetworkInterfacePatch,
    db: Session = Depends(get_db),
):
    """Partially update an existing network interface in PostgreSQL."""
    interface = db.get(NetworkInterface, interface_id)
    if interface is None:
        raise HTTPException(status_code=404, detail="Network interface not found")

    raw_updates = interface_patch.model_dump(exclude_unset=True)
    if not raw_updates:
        raise HTTPException(
            status_code=400,
            detail="At least one field must be provided.",
        )

    updates = _serialize_interface_updates(raw_updates)

    try:
        for field, value in updates.items():
            setattr(interface, field, value)
        db.commit()
        db.refresh(interface)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Invalid device_id. The specified device does not exist.",
        )

    return interface


@app.delete("/api/db/network_interfaces/{interface_id}")
def delete_database_network_interface(interface_id: int, db: Session = Depends(get_db)):
    """Delete a network interface record from PostgreSQL by primary key."""
    interface = db.get(NetworkInterface, interface_id)
    if interface is None:
        raise HTTPException(status_code=404, detail="Network interface not found")

    try:
        db.delete(interface)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete this network interface because related records exist.",
        )

    return {"message": "Network interface deleted successfully"}


# Monitoring & status endpoints backed by `ping_measurements` and
# `device_current_status`.

@app.post(
    "/api/monitoring/checks",
    status_code=201,
    response_model=MonitoringCheckResult,
)
def submit_monitoring_check(
    check: MonitoringCheckCreate,
    db: Session = Depends(get_db),
):
    """Persist a ping measurement and atomically upsert device_current_status."""
    if db.get(Device, check.device_id) is None:
        raise HTTPException(status_code=404, detail="Device not found")

    measured_at = _to_naive_utc(check.measured_at) or datetime.now(timezone.utc).replace(tzinfo=None)

    measurement = PingMeasurement(
        device_id=check.device_id,
        measured_at=measured_at,
        packets_sent=check.packets_sent,
        packets_received=check.packets_received,
        avg_rtt_ms=check.avg_rtt_ms,
    )

    current_status = db.get(DeviceCurrentStatus, check.device_id)
    is_online = check.status == "online"

    if current_status is None:
        current_status = DeviceCurrentStatus(
            device_id=check.device_id,
            status=check.status,
            last_checked=measured_at,
            response_time_ms=check.avg_rtt_ms,
            consecutive_failures=0 if is_online else 1,
        )
        db.add(current_status)
    else:
        current_status.status = check.status
        current_status.last_checked = measured_at
        current_status.response_time_ms = check.avg_rtt_ms
        current_status.consecutive_failures = (
            0 if is_online else current_status.consecutive_failures + 1
        )

    try:
        db.add(measurement)
        db.commit()
        db.refresh(measurement)
        db.refresh(current_status)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Database integrity constraint violated.",
        )

    return MonitoringCheckResult(
        measurement=measurement,
        current_status=current_status,
    )


@app.get(
    "/api/db/devices/{device_id}/status",
    response_model=DeviceCurrentStatusResponse,
)
def get_database_device_status(device_id: int, db: Session = Depends(get_db)):
    """Retrieve the current health status for a single device."""
    if db.get(Device, device_id) is None:
        raise HTTPException(status_code=404, detail="Device not found")

    status = db.get(DeviceCurrentStatus, device_id)
    if status is None:
        raise HTTPException(
            status_code=404,
            detail="No monitoring status recorded for this device.",
        )
    return status


@app.get("/api/db/status", response_model=list[DeviceCurrentStatusResponse])
def get_database_statuses(
    status: DeviceStatusLiteral | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Retrieve current status rows for all devices, optionally filtered."""
    statement = select(DeviceCurrentStatus).order_by(DeviceCurrentStatus.device_id)
    if status is not None:
        statement = statement.where(DeviceCurrentStatus.status == status)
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
    """Retrieve ping measurement history for a single device, newest first."""
    if db.get(Device, device_id) is None:
        raise HTTPException(status_code=404, detail="Device not found")

    statement = (
        select(PingMeasurement)
        .where(PingMeasurement.device_id == device_id)
        .order_by(PingMeasurement.measured_at.desc(), PingMeasurement.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return db.scalars(statement).all()


@app.get("/api/db/measurements", response_model=list[PingMeasurementResponse])
def get_database_measurements(
    device_id: int | None = Query(default=None, gt=0),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Query ping measurements across devices with optional filters."""
    statement = select(PingMeasurement)

    if device_id is not None:
        statement = statement.where(PingMeasurement.device_id == device_id)
    if since is not None:
        statement = statement.where(PingMeasurement.measured_at >= _to_naive_utc(since))
    if until is not None:
        statement = statement.where(PingMeasurement.measured_at <= _to_naive_utc(until))

    statement = (
        statement.order_by(PingMeasurement.measured_at.desc(), PingMeasurement.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return db.scalars(statement).all()
#Incident API endpoints for CRUD operations on the `Incident` model,
#interacting with the PostgreSQL database.
@app.post("/api/db/incidents", status_code=201)
def create_database_incident(
    incident: IncidentCreate,
    db: Session = Depends(get_db),
):
    """Create and persist a new incident in PostgreSQL."""
    new_incident = Incident(
        incident_type=incident.incident_type,
        severity=incident.severity,
        status=incident.status,
        first_detected=_to_naive_utc(incident.first_detected) or datetime.now(timezone.utc).replace(tzinfo=None),
        recovered_at=_to_naive_utc(incident.recovered_at),
        resolved_at=_to_naive_utc(incident.resolved_at),
    )

    try:
        db.add(new_incident)
        db.commit()
        db.refresh(new_incident)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Database integrity constraint violated.",
        )

    return new_incident
@app.get("/api/db/incidents")
def get_database_incidents(db: Session = Depends(get_db)):
    """Retrieve all incidents currently stored in PostgreSQL."""
    statement = select(Incident)
    return db.scalars(statement).all()
@app.get("/api/db/incidents/{incident_id}")
def get_database_incident(incident_id: int, db: Session = Depends(get_db)):
    """Retrieve a single incident record from PostgreSQL by primary key."""
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident
@app.patch("/api/db/incidents/{incident_id}")
def patch_database_incident(incident_id: int, incident_update: IncidentPatch, db: Session = Depends(get_db)):
    """Update an existing incident in PostgreSQL."""
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    for field, value in incident_update.dict(exclude_unset=True).items():
        setattr(incident, field, value)

    try:
        db.commit()
        db.refresh(incident)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Database integrity constraint violated.",
        )

    return incident
@app.delete("/api/db/incidents/{incident_id}")
def delete_database_incident(incident_id: int, db: Session = Depends(get_db)):
    """Delete an incident record from PostgreSQL by primary key."""
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    try:
        db.delete(incident)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete this incident because related records exist.",
        )

    return {"message": "Incident deleted successfully"}
##Ripe API endpoints for importing and querying RIPE Atlas measurement data.
# RIPE API endpoints for importing and querying RIPE Atlas measurement data.
@app.get("/api/ripe/measurements", response_model=list[RipeMeasurementResponse])
def get_ripe_measurements(db: Session = Depends(get_db)):
    """Retrieve all RIPE measurements currently stored in PostgreSQL."""
    statement = select(RipeMeasurement).order_by(RipeMeasurement.msm_id.asc())
    return db.scalars(statement).all()


@app.get("/api/ripe/probes", response_model=list[RipeProbeResponse])
def get_ripe_probes(db: Session = Depends(get_db)):
    """Retrieve all RIPE probes currently stored in PostgreSQL."""
    statement = select(RipeProbe).order_by(RipeProbe.probe_id.asc())
    return db.scalars(statement).all()


@app.get("/api/ripe/ping_results", response_model=list[RipePingResultResponse])
def get_ripe_ping_results(db: Session = Depends(get_db)):
    """Retrieve all RIPE ping results currently stored in PostgreSQL."""
    statement = select(RipePingResult).order_by(
        RipePingResult.measured_at.desc(),
        RipePingResult.id.desc(),
    )
    return db.scalars(statement).all()


@app.post("/api/ripe/import", status_code=201, response_model=RipeImportSummary)
def import_ripe_measurement_data(
    import_request: RipeImportRequest,
    db: Session = Depends(get_db),
):
    """Import RIPE measurement data into PostgreSQL."""
    # Upsert the measurement
    measurement_data = import_request.measurement.model_dump()
    measurement = db.get(RipeMeasurement, measurement_data["msm_id"])
    if measurement is None:
        measurement = RipeMeasurement(**measurement_data)
        db.add(measurement)
    else:
        for field, value in measurement_data.items():
            setattr(measurement, field, value)

    # Upsert probes and insert ping results
    probes_upserted = 0
    results_inserted = 0

    for result_data in import_request.results:
        probe = db.get(RipeProbe, result_data.probe_id)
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
            **result_data.model_dump(exclude={"address_family"}),
        )
        result.measurement = measurement
        result.probe = probe
        db.add(result)
        results_inserted += 1

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Database integrity constraint violated.",
        )

    return RipeImportSummary(
        msm_id=measurement.msm_id,
        probes_upserted=probes_upserted,
        results_inserted=results_inserted,
    )