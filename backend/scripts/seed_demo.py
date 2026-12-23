"""Populate an empty development database with a simulated workspace."""
import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import Device, DeviceCurrentStatus, Location, PingMeasurement, Incident

NAMES = [
    ("core-router-01", "Router", "Cisco IOS XE", "New York · HQ"),
    ("prod-web-01", "Server", "Ubuntu 24.04", "New York · HQ"),
    ("edge-switch-03", "Switch", "ArubaOS", "London · Office"),
    ("db-primary-01", "Server", "Debian 12", "New York · HQ"),
    ("firewall-east-01", "Firewall", "PAN-OS", "New York · HQ"),
    ("eng-workstation-04", "Workstation", "Windows 11", "London · Office"),
    ("core-router-02", "Router", "Cisco IOS XE", "London · Office"),
    ("backup-srv-01", "Server", "Ubuntu 24.04", "Frankfurt · DC"),
    ("access-switch-01", "Switch", "Cisco IOS", "Frankfurt · DC"),
    ("app-server-02", "Server", "Rocky Linux 9", "Frankfurt · DC"),
    ("design-pc-02", "Workstation", "macOS", "New York · HQ"),
    ("edge-switch-07", "Switch", "ArubaOS", "London · Office"),
    ("api-server-03", "Server", "Ubuntu 24.04", "Frankfurt · DC"),
    ("vpn-gateway-01", "Firewall", "PAN-OS", "New York · HQ"),
    ("ops-pc-01", "Workstation", "Windows 11", "London · Office"),
    ("storage-01", "Server", "Debian 12", "Frankfurt · DC"),
    ("dist-switch-02", "Switch", "Cisco IOS", "New York · HQ"),
    ("proxy-01", "Server", "Ubuntu 24.04", "Frankfurt · DC"),
    ("access-switch-04", "Switch", "ArubaOS", "London · Office"),
    ("build-server-01", "Server", "Rocky Linux 9", "Frankfurt · DC"),
    ("finance-pc-03", "Workstation", "Windows 11", "New York · HQ"),
    ("wan-router-01", "Router", "Cisco IOS XE", "Frankfurt · DC"),
    ("cache-server-01", "Server", "Debian 12", "Frankfurt · DC"),
    ("lab-switch-01", "Switch", "Cisco IOS", "London · Office"),
]


def main():
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with SessionLocal() as db:
        if db.scalar(select(Device.id).limit(1)) is not None:
            print("Device inventory is not empty; seed skipped.")
            return
        locations = {}
        for i, (name, kind, os, place) in enumerate(NAMES):
            if place not in locations:
                loc = Location(building_name=place, address=place)
                db.add(loc)
                db.flush()
                locations[place] = loc.id
            device = Device(name=name, device_type=kind, operating_system=os,
                location_id=locations[place], ip_address=f"10.24.{i//10+1}.{i+10}")
            db.add(device)
            db.flush()
            state = "unreachable" if i in (2, 11) else "unknown" if i == 23 else "online"
            if state != "unknown":
                for n in range(48):
                    failed = state == "unreachable" and n >= 44
                    db.add(PingMeasurement(device_id=device.id, measured_at=now-timedelta(minutes=(47-n)*30),
                        packets_sent=3, packets_received=0 if failed else 3,
                        avg_rtt_ms=None if failed else round(12 + 4*math.sin(n*.7+i) + 2*math.cos(n*.3), 2),
                        check_status="unreachable" if failed else "online"))
            db.add(DeviceCurrentStatus(device_id=device.id, status=state,
                last_checked=None if state == "unknown" else now,
                response_time_ms=14 if state == "online" else None,
                consecutive_failures=4 if state == "unreachable" else 0))
            if state == "unreachable":
                incident = Incident(incident_type="Device Unreachable", severity="high", status="open",
                    first_detected=now-timedelta(hours=2+i))
                incident.devices.append(device)
                db.add(incident)
        db.commit()
    print("Demo workspace created.")


if __name__ == "__main__":
    main()
