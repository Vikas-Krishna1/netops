"""PostgreSQL integration tests. Set NETOPS_TEST_DATABASE_URL to a migrated test database."""
import os

import pytest


@pytest.fixture
def client_and_db(monkeypatch):
    url = os.getenv("NETOPS_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set NETOPS_TEST_DATABASE_URL to run PostgreSQL integration tests")
    monkeypatch.setenv("NETOPS_DEMO_MODE", "true")
    monkeypatch.setenv("APP_ENV", "development")
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.database import get_db
    from app.main import app

    engine = create_engine(url)
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint", autoflush=False)
        app.dependency_overrides[get_db] = lambda: session
        try:
            with TestClient(app) as client:
                yield client, session
        finally:
            app.dependency_overrides.pop(get_db, None)
            session.close()
            transaction.rollback()
    engine.dispose()


def test_device_lifecycle_and_incident_recovery(client_and_db):
    from app.main import submit_monitoring_check
    from app.schemas.monitoring import MonitoringCheckCreate

    client, db = client_and_db
    payload = dict(name="integration-test", ip_address="192.0.2.10", device_type="Server",
                   operating_system="Linux", location="Integration test")
    response = client.post("/api/ops/devices", json=payload)
    assert response.status_code == 201
    device_id = response.json()["id"]
    assert client.put(f"/api/ops/devices/{device_id}", json={**payload, "name": "updated"}).status_code == 200
    assert client.get(f"/api/ops/devices/{device_id}").json()["name"] == "updated"

    for _ in range(3):
        submit_monitoring_check(MonitoringCheckCreate(device_id=device_id, status="unreachable",
                                                      packets_sent=3, packets_received=0), db)
    incidents = [i for i in client.get("/api/ops/incidents").json() if device_id in i["device_ids"]]
    assert len(incidents) == 1
    assert incidents[0]["status"] == "open"
    submit_monitoring_check(MonitoringCheckCreate(device_id=device_id, status="online", packets_sent=3,
                                                  packets_received=3, avg_rtt_ms=10), db)
    incidents = [i for i in client.get("/api/ops/incidents").json() if device_id in i["device_ids"]]
    assert incidents[0]["status"] == "monitoring"
    assert client.patch(f"/api/ops/incidents/{incidents[0]['id']}", json={"status": "resolved"}).status_code == 200
    assert len(client.get(f"/api/ops/history?device_id={device_id}").json()) == 4
    assert client.delete(f"/api/ops/devices/{device_id}").status_code == 204
    assert client.get(f"/api/ops/devices/{device_id}").status_code == 404
