# NetOps operations guide

## Start the demo

With Docker and Docker Compose installed, run `docker compose up --build` from the repository root. Open [NetOps](http://localhost:5173) or [API documentation](http://localhost:8000/docs).

Compose starts PostgreSQL, applies migrations, seeds an empty inventory, starts the API and runs a monitoring worker. The demo uses simulated checks and bypasses authentication for local development. The database volume survives restarts. Use `docker compose down` to stop services while keeping data. Deleting the volume removes stored data.

## Explore the application

- Dashboard shows device counts, current health, response-time history, inventory and active incidents.
- Devices supports searching, filtering, creating, editing and deleting records. Select a device for details and a manual check.
- Monitoring shows recent measurements, packet loss and response times. Select a time range to change the chart.
- Incidents lets you review and resolve issues. Three consecutive unreachable checks open an incident. A successful check moves an open incident to monitoring. An operator can then resolve it.

Deleting a device also removes its measurements and interfaces. Incident records remain available, with that device association removed.

## Follow the data

1. `frontend/src/App.tsx` calls the operations API and renders the returned data.
2. `backend/app/api/operations.py` validates inventory requests and queries SQLAlchemy models.
3. `backend/app/monitoring/worker.py` schedules checks. `engine.py` executes ping or simulates results.
4. `submit_monitoring_check` in `backend/app/main.py` stores measurements and updates status and incidents.
5. Alembic migrations in `backend/migrations/versions` manage PostgreSQL schema changes.

## Local development

Use Python 3.12, Node 24 and PostgreSQL. From `backend`, create a virtual environment, install `requirements.txt`, copy `.env.example` to `.env`, and configure database URLs and a random JWT secret. Run `alembic upgrade head`, then `uvicorn app.main:app --reload`. Run `python -m app.monitoring.worker` in a second terminal. From `frontend`, run `npm ci` and `npm run dev`. Set `NETOPS_DEMO_MODE=true` and `NETOPS_SIMULATE_CHECKS=true` only for a local demo. Seed it with `python -m scripts.seed_demo` on an empty database.

For real checks, disable simulation and ensure the worker has access to the ping executable and the target network. Configure authentication and restrict network access before deployment. Compose credentials and the JWT secret are development defaults. This project needs further production security review.

## Verify changes

Run `npm run build` and `npm run lint` in `frontend`. Run `pytest` in `backend`. To run the PostgreSQL integration test, set `NETOPS_TEST_DATABASE_URL` to a separate migrated test database. The test rolls back its changes. Manual security scripts remain at the backend root.
