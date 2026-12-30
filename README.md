# NetOps — IT Infrastructure & Network Operations Platform

A full-stack IT infrastructure and network operations project focused on device inventory, network monitoring, measurement ingestion, and incident management.

NetOps combines Python, FastAPI, SQLAlchemy, PostgreSQL, and a React/TypeScript frontend to explore how infrastructure data can be collected, validated, stored, and exposed through a structured API.

**Project status:** Active development  
**Backend version:** 0.2.0  
**Environment:** Development and simulated infrastructure

## Overview

Modern IT environments contain interconnected servers, workstations, routers, switches, and network appliances. Maintaining visibility into these systems requires more than a device inventory: administrators need structured information about connectivity, performance, operational state, and incidents.

NetOps is being developed as a centralized platform for managing infrastructure records and working with network measurement data.

The backend provides REST API functionality for infrastructure entities, monitoring records, incidents, and external measurement datasets. The frontend is currently an initial React/Vite scaffold and remains under development.

## Core Capabilities

### Infrastructure Management

The backend includes API functionality for managing infrastructure information, including:

- Devices
- Locations
- Network interfaces
- Device attributes and relationships
- Structured request validation
- Database-backed record operations

### Network Monitoring

NetOps includes data structures and API functionality for monitoring measurements and device status.

Monitoring-related capabilities include:

- Ping measurement ingestion.
- Historical measurement retrieval.
- Current device status records.
- Consecutive-failure threshold logic.
- Separation of measurement data from device inventory.
- Operational status and incident tracking.

The current backend defines a three-consecutive-failure threshold for opening a monitoring-related incident.

### Incident Management

The incident API supports structured operational records.

Implemented API operations include:

- Creating incidents.
- Retrieving incident records.
- Filtering by status and severity.
- Updating incident information.
- Deleting incident records.
- Associating incidents with affected devices.
- Validating incident timestamp relationships.

Supported incident status values include:

- `open`
- `monitoring`
- `resolved`

Severity values include:

- `low`
- `medium`
- `high`
- `critical`

### RIPE Atlas Integration

NetOps includes API functionality for importing and querying RIPE Atlas measurement information.

The integration supports:

- Measurement metadata.
- Probe records.
- Ping result records.
- Round-trip-time fields.
- Packet counts.
- Batch measurement imports.
- Duplicate-record validation.
- Database-backed retrieval.

Official resource: [RIPE Atlas](https://atlas.ripe.net/)

### Network Dataset Processing

The project also explores importing and processing network datasets.

A planned analytical source is CIC-IDS2017, a publicly available network intrusion detection dataset.

Potential applications include:

- CSV ingestion.
- Data validation and cleaning.
- Network flow analysis.
- Structured dataset storage.
- Traffic feature exploration.

Official resource: [CIC-IDS2017](https://www.unb.ca/cic/datasets/ids-2017.html)

Dataset analysis is distinct from live infrastructure monitoring; importing a dataset does not mean the application is detecting live network attacks.

## System Architecture

```text
                 IT ADMINISTRATOR
                        |
                        v
              +-------------------+
              |   React Frontend  |
              |   TypeScript      |
              |   Vite            |
              +-------------------+
                        |
                   HTTP / REST
                        |
                        v
              +-------------------+
              |    FastAPI        |
              |    Backend API    |
              +-------------------+
                        |
       +----------------+----------------+
       |                |                |
       v                v                v
  Inventory        Monitoring        Incidents
  Management        Services         Management
       |                |                |
       +----------------+----------------+
                        |
                        v
              +-------------------+
              |   SQLAlchemy      |
              |   ORM             |
              +-------------------+
                        |
                        v
              +-------------------+
              |   PostgreSQL      |
              +-------------------+

       External / Analytical Data Sources
                        |
             +----------+----------+
             |                     |
             v                     v
         RIPE Atlas            Network Datasets
```

The backend is organized into separate application concerns, including API functionality, models, schemas, core configuration, and services.

## Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | React | User interface |
| Frontend language | TypeScript | Type-safe development |
| Frontend tooling | Vite | Development and build tooling |
| Backend | Python | Application logic |
| API framework | FastAPI | REST API |
| ORM | SQLAlchemy | Relational database interaction |
| Database | PostgreSQL | Persistent data storage |
| Migrations | Alembic | Database schema versioning |
| Validation | Pydantic | Request and response validation |
| Security | SlowAPI and application middleware | Rate limiting and security controls |
| Testing | Pytest | Automated testing |
| External measurements | RIPE Atlas | Network measurement data |
| Version control | Git and GitHub | Source control |

## Repository Structure

```text
netops/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── main.py
│   │
│   ├── tests/
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── index.html
│
├── README.md
└── .gitignore
```

Directory contents may evolve as implementation continues.

## Getting Started

### Prerequisites

- Python
- Node.js and npm
- PostgreSQL
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/Vikas-Krishna1/netops.git
cd netops
```

### 2. Set Up the Backend

Create and activate a virtual environment:

```bash
cd backend
python -m venv .venv
```

**macOS / Linux**

```bash
source .venv/bin/activate
```

**Windows**

```powershell
.venv\Scripts\Activate.ps1
```

Install the backend dependencies:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Configure the PostgreSQL connection using the application's database configuration before starting the API. PostgreSQL must be running and the configured database must exist.

### 3. Start the Backend

From the `backend` directory:

```bash
uvicorn app.main:app --reload
```

The API should be available at:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

Alternative API documentation:

```text
http://127.0.0.1:8000/redoc
```

### 4. Set Up the Frontend

Open another terminal:

```bash
cd netops/frontend
npm install
npm run dev
```

Vite's development server will display the local frontend address in the terminal.

**Note:** The frontend is currently a starter scaffold. The full infrastructure dashboard and API-connected workflows are still under development.

## API Overview

The backend exposes API functionality across several areas.

| Area | Example functionality |
|---|---|
| Authentication | Authentication routes under `/api/auth` |
| Devices | Infrastructure device management |
| Locations | Location records |
| Network interfaces | Interface records |
| Monitoring | Ping measurements and current status |
| Incidents | Incident creation, retrieval, filtering, and updates |
| RIPE Atlas | Measurement, probe, and ping-result operations |
| Dataset processing | Network dataset import and record management |

For the exact request schemas, parameters, and available routes, use the interactive API documentation at `/docs` after starting the backend.

## Engineering Focus

NetOps is intended to demonstrate practical engineering across several areas:

**Networking and Infrastructure**
- IP addressing and connectivity.
- Network measurement concepts.
- Device and interface management.
- Monitoring and operational status.

**Backend Engineering**
- REST API design.
- Request and response validation.
- Application modularity.
- Error handling.
- Rate limiting and security middleware.

**Database Engineering**
- Relational data modeling.
- SQLAlchemy ORM.
- Database constraints and relationships.
- Schema migrations.
- Historical measurement storage.

**Data Engineering**
- External data ingestion.
- Structured validation.
- Duplicate detection.
- Batch processing.
- Network measurement analysis.

## Development Roadmap

- [x] Establish FastAPI backend.
- [x] Implement infrastructure data models and schemas.
- [x] Add device, location, and network-interface API functionality.
- [x] Implement monitoring and incident API functionality.
- [x] Add RIPE Atlas measurement import and retrieval functionality.
- [x] Establish backend dependency management.
- [ ] Complete and validate the React frontend.
- [ ] Connect frontend workflows to backend endpoints.
- [ ] Complete database deployment configuration.
- [ ] Expand automated test coverage.
- [ ] Add deployment documentation.
- [ ] Publish an integrated end-to-end demonstration.

## Current Scope and Limitations

NetOps is an active development project.

The backend contains implemented API functionality, but the repository should not yet be represented as a finished enterprise monitoring product.

The current frontend is still a Vite starter application. The project also requires a correctly configured PostgreSQL environment before database-backed functionality can be demonstrated locally.

The platform is being developed incrementally, with simulated infrastructure and imported measurement data used to support development and testing.

## Author

**Vikas Krishna**  
GitHub: [Vikas-Krishna1](https://github.com/Vikas-Krishna1)
