from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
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
from app.schemas.device import DeviceCreate, DevicePatch, DeviceUpdate
from app.schemas.incident import IncidentCreate, IncidentPatch, IncidentResponse
from app.schemas.location import LocationCreate, LocationPatch, LocationUpdate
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


def _clean_flow_features(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize non-finite floats before inserting into JSONB."""
    cleaned: dict[str, Any] = {}
    for key, value in raw.items():
        if isinstance(value, float) and (
            value != value or value in (float("inf"), float("-inf"))
        ):
            cleaned[key] = None
        else:
            cleaned[key] = value
    return cleaned


@app.get("/")
def root():
    """Return a welcome message to verify the NetOps API is reachable."""
    return {"message": "Welcome to NetOps"}


@app.get("/health")
def health_check():
    """Return a lightweight liveness indicator for probes and load balancers."""
    return {"status": "healthy"}


# --------------------------------------------------
# Devices
# --------------------------------------------------

@app.get("/api/db/devices")
def get_database_devices(db: Session = Depends(get_db)):
    statement = select(Device)
    return db.scalars(statement).all()


@app.get("/api/db/devices/{device_id}")
def get_database_device(device_id: int, db: Session = Depends(get_db)):
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@app.post("/api/db/devices", status_code=201)
def create_database_device(device: DeviceCreate, db: Session = Depends(get_db)):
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


# --------------------------------------------------
# Locations
# --------------------------------------------------

@app.post("/api/db/locations", status_code=201)
def create_database_location(location: LocationCreate, db: Session = Depends(get_db)):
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
    statement = select(Location)
    return db.scalars(statement).all()


@app.get("/api/db/locations/{location_id}")
def get_database_location(location_id: int, db: Session = Depends(get_db)):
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
    location = db.get(Location, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="Location not found")
    updates = location_patch.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="At least one field must be provided.")
    try:
        for field, value in updates.items():
            setattr(location, field, value)
        db.commit()
        db.refresh(location)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Database integrity constraint violated.")
    return location


# --------------------------------------------------
# Network Interfaces
# --------------------------------------------------

@app.get("/api/db/network_interfaces")
def get_database_network_interfaces(db: Session = Depends(get_db)):
    statement = select(NetworkInterface)
    return db.scalars(statement).all()


@app.get("/api/db/network_interfaces/{interface_id}")
def get_database_network_interface(interface_id: int, db: Session = Depends(get_db)):
    interface = db.get(NetworkInterface, interface_id)
    if interface is None:
        raise HTTPException(status_code=404, detail="Network interface not found")
    return interface


@app.post("/api/db/network_interfaces", status_code=201)
def create_database_network_interface(
    interface: NetworkInterfaceCreate,
    db: Session = Depends(get_db),
):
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
    interface = db.get(NetworkInterface, interface_id)
    if interface is None:
        raise HTTPException(status_code=404, detail="Network interface not found")
    raw_updates = interface_patch.model_dump(exclude_unset=True)
    if not raw_updates:
        raise HTTPException(status_code=400, detail="At least one field must be provided.")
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


# --------------------------------------------------
# Monitoring & Status
# --------------------------------------------------

@app.post(
    "/api/monitoring/checks",
    status_code=201,
    response_model=MonitoringCheckResult,
)
def submit_monitoring_check(check: MonitoringCheckCreate, db: Session = Depends(get_db)):
    if db.get(Device, check.device_id) is None:
        raise HTTPException(status_code=404, detail="Device not found")

    measured_at = _to_naive_utc(check.measured_at) or datetime.now(timezone.utc).replace(
        tzinfo=None
    )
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
        raise HTTPException(status_code=400, detail="Database integrity constraint violated.")

    return MonitoringCheckResult(measurement=measurement, current_status=current_status)


@app.get(
    "/api/db/devices/{device_id}/status",
    response_model=DeviceCurrentStatusResponse,
)
def get_database_device_status(device_id: int, db: Session = Depends(get_db)):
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


# --------------------------------------------------
# Incidents
# --------------------------------------------------

@app.post("/api/db/incidents", status_code=201, response_model=IncidentResponse)
def create_database_incident(incident: IncidentCreate, db: Session = Depends(get_db)):
    new_incident = Incident(
        incident_type=incident.incident_type,
        severity=incident.severity,
        status=incident.status,
        first_detected=_to_naive_utc(incident.first_detected)
        or datetime.now(timezone.utc).replace(tzinfo=None),
        recovered_at=_to_naive_utc(incident.recovered_at),
        resolved_at=_to_naive_utc(incident.resolved_at),
    )
    try:
        db.add(new_incident)
        db.commit()
        db.refresh(new_incident)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Database integrity constraint violated.")
    return new_incident


@app.get("/api/db/incidents", response_model=list[IncidentResponse])
def get_database_incidents(db: Session = Depends(get_db)):
    statement = select(Incident).order_by(Incident.first_detected.desc(), Incident.id.desc())
    return db.scalars(statement).all()


@app.get("/api/db/incidents/{incident_id}", response_model=IncidentResponse)
def get_database_incident(incident_id: int, db: Session = Depends(get_db)):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@app.patch("/api/db/incidents/{incident_id}", response_model=IncidentResponse)
def patch_database_incident(
    incident_id: int,
    incident_update: IncidentPatch,
    db: Session = Depends(get_db),
):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    updates = incident_update.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="At least one field must be provided.")

    for ts_field in ("first_detected", "recovered_at", "resolved_at"):
        if ts_field in updates:
            updates[ts_field] = _to_naive_utc(updates[ts_field])

    for field, value in updates.items():
        setattr(incident, field, value)

    try:
        db.commit()
        db.refresh(incident)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Database integrity constraint violated.")
    return incident


@app.delete("/api/db/incidents/{incident_id}")
def delete_database_incident(incident_id: int, db: Session = Depends(get_db)):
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


# --------------------------------------------------
# RIPE Atlas
# --------------------------------------------------

@app.get("/api/ripe/measurements", response_model=list[RipeMeasurementResponse])
def get_ripe_measurements(db: Session = Depends(get_db)):
    statement = select(RipeMeasurement).order_by(RipeMeasurement.msm_id.asc())
    return db.scalars(statement).all()


@app.get("/api/ripe/probes", response_model=list[RipeProbeResponse])
def get_ripe_probes(db: Session = Depends(get_db)):
    statement = select(RipeProbe).order_by(RipeProbe.probe_id.asc())
    return db.scalars(statement).all()


@app.get("/api/ripe/ping_results", response_model=list[RipePingResultResponse])
def get_ripe_ping_results(db: Session = Depends(get_db)):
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
    measurement_data = import_request.measurement.model_dump()
    measurement = db.get(RipeMeasurement, measurement_data["msm_id"])
    if measurement is None:
        measurement = RipeMeasurement(**measurement_data)
        db.add(measurement)
    else:
        for field, value in measurement_data.items():
            setattr(measurement, field, value)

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

        result = RipePingResult(**result_data.model_dump(exclude={"address_family"}))
        result.measurement = measurement
        result.probe = probe
        db.add(result)
        results_inserted += 1

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Database integrity constraint violated.")

    return RipeImportSummary(
        msm_id=measurement.msm_id,
        probes_upserted=probes_upserted,
        results_inserted=results_inserted,
    )


# --------------------------------------------------
# Datasets (CIC Flow Records)
# --------------------------------------------------

@app.post("/api/datasets/imports", status_code=201, response_model=DatasetImportResponse)
def start_dataset_import(
    payload: DatasetImportCreate,
    db: Session = Depends(get_db),
):
    batch = DatasetImport(
        filename=payload.filename,
        import_status="processing",
        record_count=0,
    )
    db.add(batch)
    db.flush()

    records: list[CicFlowRecordCreate] = payload.records
    flow_rows = [
        CicFlowRecord(
            import_id=batch.id,
            label=rec.label.strip(),
            features=_clean_flow_features(rec.features),
        )
        for rec in records
    ]

    try:
        if flow_rows:
            db.add_all(flow_rows)
        batch.record_count = len(flow_rows)
        batch.import_status = "completed"
        db.commit()
        db.refresh(batch)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Database integrity constraint violated during dataset import.",
        )

    return batch


@app.get("/api/datasets/imports", response_model=list[DatasetImportResponse])
def list_dataset_imports(
    status: ImportStatus | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = select(DatasetImport).order_by(
        DatasetImport.imported_at.desc(),
        DatasetImport.id.desc(),
    )
    if status is not None:
        stmt = stmt.where(DatasetImport.import_status == status)
    return db.scalars(stmt.limit(limit).offset(offset)).all()


@app.get("/api/datasets/imports/{import_id}", response_model=DatasetImportResponse)
def get_dataset_import(import_id: int, db: Session = Depends(get_db)):
    batch = db.get(DatasetImport, import_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Dataset import not found")
    return batch


@app.get("/api/datasets/flows", response_model=list[CicFlowRecordResponse])
def query_dataset_flows(
    import_id: int | None = Query(default=None, gt=0),
    label: str | None = Query(default=None),
    feature_key: str | None = Query(default=None),
    feature_value: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = select(CicFlowRecord)
    if import_id is not None:
        stmt = stmt.where(CicFlowRecord.import_id == import_id)
    if label is not None:
        stmt = stmt.where(CicFlowRecord.label == label)
    if feature_key is not None and feature_value is not None:
        stmt = stmt.where(
            func.jsonb_extract_path_text(CicFlowRecord.features, feature_key) == feature_value
        )
    stmt = stmt.order_by(CicFlowRecord.id.desc()).limit(limit).offset(offset)
    return db.scalars(stmt).all()


@app.get("/api/datasets/flows/{flow_id}", response_model=CicFlowRecordResponse)
def get_dataset_flow(flow_id: int, db: Session = Depends(get_db)):
    flow = db.get(CicFlowRecord, flow_id)
    if flow is None:
        raise HTTPException(status_code=404, detail="Flow record not found")
    return flow