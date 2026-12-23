"""ICMP checks for explicitly registered IP addresses."""
import os
import random
import re
import subprocess
import sys
from ipaddress import ip_address

from app.schemas.monitoring import MonitoringCheckCreate


def check_device(device_id: int, address: str | None) -> MonitoringCheckCreate:
    if not address:
        return MonitoringCheckCreate(device_id=device_id, status="unknown", packets_sent=0, packets_received=0)
    try:
        address = str(ip_address(address))
    except ValueError:
        return MonitoringCheckCreate(device_id=device_id, status="monitoring_error", packets_sent=0,
                                     packets_received=0, error="Invalid IP address")
    if os.getenv("NETOPS_SIMULATE_CHECKS", "false").lower() == "true":
        # Stable device behavior for the local demonstration environment.
        failed = device_id % 12 == 0
        return MonitoringCheckCreate(device_id=device_id, status="unreachable" if failed else "online",
            packets_sent=3, packets_received=0 if failed else 3,
            avg_rtt_ms=None if failed else round(random.uniform(3, 25), 2))
    command = ["ping", "-n", "-c", "3"]
    if sys.platform == "darwin":
        command += ["-W", "1000"]
    else:
        command += ["-W", "1"]
    command.append(address)
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=8, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        return MonitoringCheckCreate(device_id=device_id, status="monitoring_error", packets_sent=0,
            packets_received=0, error=type(exc).__name__)
    # Linux uses "3 packets transmitted, 2 received"; macOS adds "packets".
    counts = re.search(r'(\d+) packets transmitted,\s*(\d+)(?: packets)? received', result.stdout)
    if result.returncode not in (0, 1) or not counts:
        return MonitoringCheckCreate(device_id=device_id, status="monitoring_error", packets_sent=0,
            packets_received=0, error=(result.stderr.strip() or "Ping could not execute")[:255])
    sent, received = map(int, counts.groups())
    rtt = re.search(r'(?:rtt|round-trip) min/avg/max(?:/[^ ]+)?\s*=\s*[\d.]+/([\d.]+)', result.stdout)
    return MonitoringCheckCreate(device_id=device_id, status="online" if received else "unreachable",
        packets_sent=sent, packets_received=received, avg_rtt_ms=float(rtt.group(1)) if rtt else None)
