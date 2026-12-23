"""Dashboard API. In production all operations require an authenticated user."""
import os
from datetime import datetime, timedelta, timezone
from ipaddress import IPv4Address, IPv6Address
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, func, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models import Device, DeviceCurrentStatus, Location, PingMeasurement, Incident, NetworkInterface

router = APIRouter()


def access(user=Depends(get_current_user)):
    return user


def require_access():
    # Demo access is an explicit opt-in; production always requires a token.
    if os.getenv("NETOPS_DEMO_MODE", "false").lower() == "true" and os.getenv("APP_ENV", "development") == "development":
        return None
    from fastapi import Request
    # Authentication is resolved by the dependency below when demo mode is off.
    return None


def is_demo():
    return os.getenv("NETOPS_DEMO_MODE", "false").lower() == "true" and os.getenv("APP_ENV", "development") == "development"


# Keep authentication dependency resolution conditional without bypassing token validation.
from fastapi import Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
bearer = HTTPBearer(auto_error=False)


def authorize(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    if is_demo():
        return
    return get_current_user(credentials=credentials, db=db)


router.dependencies.append(Depends(authorize))


class DeviceInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    ip_address: IPv4Address | IPv6Address
    device_type: Literal["Server", "Workstation", "Router", "Switch", "Firewall", "Other"]
    operating_system: str | None = Field(default=None, max_length=100)
    location: str = Field(min_length=1, max_length=100)

    model_config = ConfigDict(str_strip_whitespace=True)


def find_device(db, device_id):
    device = db.get(Device, device_id)
    if not device:
        raise HTTPException(404, "Device not found.")
    return device


def save(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A related record prevents this operation.")


def location_for(db, name):
    location = db.scalar(select(Location).where(Location.building_name == name))
    if location is None:
        location = Location(building_name=name, address=name)
        db.add(location)
        db.flush()
    return location


def device_view(db, device, locations=None, statuses=None):
    location = locations.get(device.location_id) if locations is not None else db.get(Location, device.location_id)
    status = statuses.get(device.id) if statuses is not None else db.get(DeviceCurrentStatus, device.id)
    ip = device.ip_address
    if not ip:
        interface = db.scalar(select(NetworkInterface).where(NetworkInterface.device_id == device.id, NetworkInterface.ip_address.is_not(None)).limit(1))
        ip = str(interface.ip_address).split("/")[0] if interface else None
    state = status.status if status else "unknown"
    return dict(id=device.id, name=device.name, ip_address=ip, device_type=device.device_type,
                operating_system=device.operating_system, location=location.building_name if location else "Unassigned",
                status="unreachable" if state == "offline" else state,
                last_checked=status.last_checked if status else None,
                response_time_ms=float(status.response_time_ms) if status and status.response_time_ms is not None else None,
                consecutive_failures=status.consecutive_failures if status else 0)


@router.get("/devices")
def devices(db: Session = Depends(get_db)):
    locations = {x.id: x for x in db.scalars(select(Location))}
    statuses = {x.device_id: x for x in db.scalars(select(DeviceCurrentStatus))}
    return [device_view(db, x, locations, statuses) for x in db.scalars(select(Device).order_by(Device.id))]


@router.get("/devices/{device_id}")
def device_detail(device_id: int, db: Session = Depends(get_db)):
    return device_view(db, find_device(db, device_id))


def apply_device(db, device, data):
    device.name = data.name
    device.ip_address = str(data.ip_address)
    device.device_type = data.device_type
    device.operating_system = data.operating_system or None
    device.location_id = location_for(db, data.location).id


@router.post("/devices", status_code=201)
def create_device(data: DeviceInput, db: Session = Depends(get_db)):
    device = Device()
    apply_device(db, device, data)
    db.add(device)
    save(db)
    return device_view(db, device)


@router.put("/devices/{device_id}")
def update_device(device_id: int, data: DeviceInput, db: Session = Depends(get_db)):
    device = find_device(db, device_id)
    apply_device(db, device, data)
    save(db)
    return device_view(db, device)


@router.delete("/devices/{device_id}", status_code=204)
def remove_device(device_id: int, db: Session = Depends(get_db)):
    device = find_device(db, device_id)
    # Remove dependent monitoring rows and interface rows; preserve incident records.
    device.incidents.clear()
    db.execute(delete(PingMeasurement).where(PingMeasurement.device_id == device_id))
    db.execute(delete(DeviceCurrentStatus).where(DeviceCurrentStatus.device_id == device_id))
    db.execute(delete(NetworkInterface).where(NetworkInterface.device_id == device_id))
    db.delete(device)
    save(db)


@router.get("/history")
def history(device_id: int | None = None, hours: int = Query(24, ge=1, le=720),
            limit: int = Query(1000, ge=1, le=10000), db: Session = Depends(get_db)):
    query = select(PingMeasurement).where(PingMeasurement.measured_at >=
        datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=hours))
    if device_id is not None:
        query = query.where(PingMeasurement.device_id == device_id)
    rows = db.scalars(query.order_by(PingMeasurement.measured_at.desc()).limit(limit)).all()
    return [dict(id=x.id, device_id=x.device_id, measured_at=x.measured_at,
                 status=x.check_status, response_time_ms=float(x.avg_rtt_ms) if x.avg_rtt_ms is not None else None,
                 packet_loss=round(100 * (x.packets_sent-x.packets_received)/x.packets_sent, 2) if x.packets_sent else None,
                 error=x.error) for x in reversed(rows)]


def incident_view(x):
    return dict(id=x.id, incident_type=x.incident_type, severity=x.severity, status=x.status,
                first_detected=x.first_detected, recovered_at=x.recovered_at, resolved_at=x.resolved_at,
                device_ids=[d.id for d in x.devices], device_names=[d.name for d in x.devices])


@router.get("/incidents")
def incidents(db: Session = Depends(get_db)):
    return [incident_view(x) for x in db.scalars(select(Incident).order_by(Incident.first_detected.desc()))]


class IncidentUpdate(BaseModel):
    status: Literal["open", "monitoring", "resolved"]


@router.patch("/incidents/{incident_id}")
def update_incident(incident_id: int, data: IncidentUpdate, db: Session = Depends(get_db)):
    incident = db.get(Incident, incident_id)
    if not incident:
        raise HTTPException(404, "Incident not found.")
    incident.status = data.status
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    incident.resolved_at = now if data.status == "resolved" else None
    if data.status == "monitoring" and incident.recovered_at is None:
        incident.recovered_at = now
    save(db)
    return incident_view(incident)


@router.get("/meta")
def meta():
    return {"demo": is_demo(), "interval_seconds": int(os.getenv("MONITOR_INTERVAL_SECONDS", "30"))}


@router.post("/devices/{device_id}/check")
def run_check(device_id: int, db: Session = Depends(get_db)):
    from app.monitoring.engine import check_device
    from app.main import submit_monitoring_check
    device = find_device(db, device_id)
    view = device_view(db, device)
    check = check_device(device_id, view["ip_address"])
    submit_monitoring_check(check, db)
    db.refresh(device)
    return device_view(db, device)
