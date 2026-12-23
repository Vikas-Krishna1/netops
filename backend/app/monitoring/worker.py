"""Run with python -m app.monitoring.worker. One worker per PostgreSQL database."""
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select, text

from app.core.database import SessionLocal, engine
from app.models import Device, NetworkInterface
from app.monitoring.engine import check_device

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("netops.monitor")


def run_one(device_id, address):
    from app.main import submit_monitoring_check
    check = check_device(device_id, address)
    with SessionLocal() as db:
        submit_monitoring_check(check, db)


def main():
    interval = max(10, int(os.getenv("MONITOR_INTERVAL_SECONDS", "30")))
    # Session-level advisory lock prevents duplicate workers across replicas.
    with engine.connect() as lock:
        if not lock.scalar(text("SELECT pg_try_advisory_lock(728194031)")):
            raise SystemExit("A NetOps monitoring worker is already running.")
        try:
            with ThreadPoolExecutor(max_workers=12) as pool:
                while True:
                    started = time.monotonic()
                    with SessionLocal() as db:
                        targets = []
                        for device in db.scalars(select(Device)):
                            address = device.ip_address
                            if not address:
                                interface = db.scalar(select(NetworkInterface).where(
                                    NetworkInterface.device_id == device.id,
                                    NetworkInterface.ip_address.is_not(None)).limit(1))
                                address = str(interface.ip_address).split("/")[0] if interface else None
                            targets.append((device.id, address))
                    futures = [pool.submit(run_one, *target) for target in targets]
                    for future in futures:
                        try:
                            future.result()
                        except Exception:
                            log.exception("Monitoring check failed")
                    time.sleep(max(0, interval - (time.monotonic() - started)))
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(728194031)"))


if __name__ == "__main__":
    main()
