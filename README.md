# NetOps — IT Infrastructure & Network Operations Platform

**A full-stack platform for centralized IT infrastructure visibility, network monitoring, and incident management.**

> NetOps is an enterprise-inspired IT infrastructure and network operations platform designed to help IT teams manage devices, monitor network health, analyze performance measurements, and track operational incidents through a centralized interface.

**Project Status:** In Development  
**Version:** 0.1.0  
**Development Period:** December 2026 – January 2027  
**Environment:** Simulated Enterprise Infrastructure

---

## 1. Project Overview

Modern IT environments consist of interconnected servers, workstations, routers, switches, and other network infrastructure. Maintaining visibility into these systems is essential for identifying operational problems, understanding network performance, and minimizing downtime.

NetOps aims to address this challenge by providing a centralized platform for managing IT assets, monitoring network conditions, collecting performance measurements, and tracking incidents.

The platform combines networking concepts, backend development, relational database design, data processing, and frontend engineering into a single integrated application.

Rather than functioning as a simple device inventory application, NetOps is being developed as a small-scale network operations platform that connects infrastructure information with monitoring data and operational workflows.

The initial environment will use simulated enterprise devices, supplemented by public network measurement and network traffic datasets.

## 2. Project Objectives

The primary objectives are to:

- Develop a centralized inventory of enterprise IT infrastructure.
- Monitor device reachability and network performance.
- Collect and persist historical network measurements.
- Identify potential infrastructure and connectivity issues.
- Generate and manage operational incidents.
- Provide an interactive dashboard for infrastructure visibility.
- Apply relational database design and normalization principles.
- Build a modular, maintainable full-stack application.
- Explore real-world networking and network traffic datasets.

## 3. Core Features

The following features define the intended platform.

### 3.1 Device Inventory Management

Maintain a centralized inventory of infrastructure assets.

Planned capabilities:

- Register and manage devices.
- Store device names, IP addresses, types, operating systems, and locations.
- Retrieve individual device information.
- Update and remove device records.
- Associate devices with monitoring information and incidents.

Example device categories:

- Servers
- Workstations
- Routers
- Switches
- Network appliances

### 3.2 Network Monitoring

Monitor network reachability and basic performance.

Planned capabilities:

- Perform ICMP reachability checks where supported.
- Record response times (RTT).
- Calculate packet loss.
- Track monitoring timestamps.
- Maintain historical measurement records.
- Identify repeated unsuccessful checks.
- Distinguish between unreachable devices and monitoring execution errors.

Initial monitoring policy:

- Target monitoring interval: 30 seconds.
- Initial unreachable threshold: 3 consecutive unsuccessful checks.
- Initial detection window: approximately 90 seconds.

These values are configurable design assumptions, not universal networking standards.

### 3.3 Infrastructure Status

Provide visibility into the operational state of registered devices.

Planned status categories:

- Online
- Unreachable
- Unknown
- Monitoring Error

Device identity and live operational status will be modeled separately to avoid mixing relatively static inventory information with frequently changing monitoring results.

### 3.4 Incident Management

Identify and track potential operational problems.

Planned capabilities:

- Generate incidents from monitoring conditions.
- Associate incidents with affected devices.
- Record incident severity and type.
- Track detection and recovery timestamps.
- Assign incidents to technicians.
- Maintain incident status and resolution history.

Proposed incident lifecycle:

`Open → Recovered / Monitoring → Resolved`

An automatic recovery does not necessarily close an incident. Final resolution remains an operational decision.

### 3.5 Monitoring Dashboard

Develop a centralized interface for viewing infrastructure conditions.

Planned dashboard components:

- Total registered devices.
- Online and unreachable device counts.
- Infrastructure health overview.
- Network performance measurements.
- Historical monitoring information.
- Active and resolved incidents.
- Device inventory and individual device details.

---

## 4. Technology Stack

The application is designed around a modern full-stack architecture.

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | React | User interface |
| Language | TypeScript | Frontend type safety |
| Frontend tooling | Vite | Development and build tooling |
| Backend | Python | Application and monitoring logic |
| API framework | FastAPI | REST API development |
| Validation | Pydantic | Request and data validation |
| Database | PostgreSQL | Persistent relational storage |
| ORM | SQLAlchemy | Database interaction |
| Migrations | Alembic | Database schema versioning |
| Containerization | Docker | Consistent application environments |
| Testing | Pytest | Backend testing |
| Version Control | Git | Source control |
| Repository Hosting | GitHub | Project management and collaboration |

### Supporting technologies and future exploration

- Linux system administration
- ICMP and network diagnostics
- SNMP for infrastructure monitoring
- Prometheus and Grafana
- Authentication and role-based access control
- Network traffic analysis using Python and pandas

These are potential extensions and are not all part of the initial implementation.

---

## 5. System Architecture

NetOps follows a modular architecture separating the user interface, application backend, monitoring functionality, and data storage.

### High-Level Architecture

```text
                 IT ADMINISTRATOR
                        |
                        v
              +-------------------+
              |   React Frontend  |
              |   TypeScript      |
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
            +-----------+-----------+
            |           |           |
            v           v           v
       Inventory   Monitoring   Incident
        Services    Services    Services
            |           |           |
            +-----------+-----------+
                        |
                        v
              +-------------------+
              |    PostgreSQL     |
              |                   |
              | Devices           |
              | Measurements      |
              | Incidents         |
              | Users (Future)    |
              +-------------------+

                        ^
                        |
              +-------------------+
              | Monitoring Engine |
              |                   |
              | Reachability      |
              | RTT Measurements  |
              | Packet Loss       |
              | Status Detection  |
              +-------------------+
                        |
                        v
              Simulated Infrastructure
```

The monitoring engine is logically separate from the API layer, even if initially implemented within the same Python project.

This separation allows monitoring functionality to evolve independently as the application grows.

### Data Flow

1. Infrastructure devices or simulated devices provide network measurement targets.
2. The monitoring engine performs checks and collects results.
3. Monitoring results are validated and processed.
4. The backend applies monitoring and incident-management rules.
5. Structured information is stored in PostgreSQL.
6. The frontend retrieves information through REST API endpoints.
7. Administrators use the dashboard to understand infrastructure conditions and operational incidents.

---

## 6. Database Design

The database will use a relational structure designed to preserve data integrity and reduce unnecessary duplication.

### Planned Core Entities

| Entity | Responsibility |
|---|---|
| Devices | Infrastructure asset information |
| Measurements | Historical network monitoring results |
| Incidents | Operational issues and their lifecycle |
| Incident_Devices | Associates incidents with affected devices |
| Users | Administrator and technician accounts (future) |

### Initial Relationship Design

- One device can have many measurements.
- One incident can affect multiple devices.
- One device can be associated with multiple incidents.
- The Incident_Devices table represents the many-to-many relationship between incidents and devices.

The database design will be developed using entity-relationship modeling, primary keys, foreign keys, normalization, and appropriate constraints.

Historical measurements will be stored as individual records rather than repeatedly overwriting a device's previous measurements.

---

## 7. Data Sources and Dataset Integration

NetOps will combine simulated enterprise infrastructure with selected public datasets for networking and data engineering exploration.

### 7.1 RIPE Atlas

RIPE Atlas provides real-world Internet measurements collected by a global network of measurement probes.

Potential applications:

- Understanding ICMP ping measurements.
- Analyzing round-trip time.
- Calculating packet loss.
- Exploring measurement timestamps.
- Handling missing responses and measurement errors.
- Learning how network observations are structured.

RIPE Atlas data will primarily support networking education and measurement analysis.

Official resource: https://atlas.ripe.net/

### 7.2 CIC-IDS2017

CIC-IDS2017 is a publicly available network intrusion detection dataset containing labeled network traffic observations.

Potential applications:

- CSV ingestion and data cleaning.
- Feature exploration.
- Network flow analysis.
- Traffic classification.
- Understanding benign and malicious traffic labels.
- Developing data processing and validation workflows.

The dataset provides an opportunity to explore network security and analytical processing separately from the operational monitoring system.

Official resource: https://www.unb.ca/cic/datasets/ids-2017.html

### 7.3 Simulated Enterprise Infrastructure

Because public measurement and traffic datasets do not provide a complete enterprise device inventory or operational incident history, NetOps will use simulated infrastructure records.

The simulated environment will provide:

- Device inventory.
- Device locations and classifications.
- Monitoring targets.
- Simulated connectivity failures.
- Performance observations.
- Operational incidents and recovery scenarios.

This makes it possible to test the complete application without requiring access to a real enterprise network.

---

## 8. Data Engineering and Processing

An important component of NetOps is learning how to transform raw information into reliable application data.

The planned processing workflow is:

```text
       Raw Data Sources
              |
              v
       Data Ingestion
              |
              v
       Staging / Parsing
              |
              v
       Validation and Cleaning
              |
         +----+----+
         |         |
         v         v
    Valid Data   Quarantined Data
         |         |
         v         v
     Database   Error Review
         |
         v
    Application
```

Data processing principles:

- Preserve original raw datasets.
- Standardize inconsistent field names.
- Validate data types and required fields.
- Identify missing, invalid, or duplicate records.
- Retain processing errors for investigation.
- Avoid treating failed measurement execution as ordinary packet loss.
- Maintain traceability between source observations and processed records.

Python will be used for ingestion and processing, with pandas considered for analytical datasets.

---

## 9. Development Roadmap

The project will be developed incrementally, prioritizing a functional core system before advanced integrations.

### Phase 1 — Foundation and API Development

- Establish project structure.
- Configure Python virtual environment.
- Initialize FastAPI.
- Create basic health endpoints.
- Implement initial device inventory endpoints.
- Learn request validation and REST API fundamentals.

### Phase 2 — Database Integration

- Design the database schema.
- Create PostgreSQL tables.
- Implement SQLAlchemy models.
- Configure Alembic migrations.
- Replace temporary in-memory storage with persistent database storage.
- Implement database-backed device operations.

### Phase 3 — Network Monitoring

- Study ICMP and network reachability.
- Build a basic monitoring engine.
- Implement reachability checks.
- Collect RTT and packet-loss measurements.
- Persist historical results.
- Implement basic monitoring status rules.

### Phase 4 — Incident Management

- Design incident data structures.
- Implement incident-device relationships.
- Generate incidents from monitoring conditions.
- Track recovery and resolution.
- Add incident history and filtering.

### Phase 5 — Frontend Development

- Build React application structure.
- Implement device inventory interface.
- Connect frontend to FastAPI.
- Create infrastructure overview.
- Display monitoring measurements.
- Build incident management views.

### Phase 6 — Testing and Deployment

- Add backend automated tests.
- Validate API behavior and error handling.
- Test database relationships.
- Configure Docker.
- Prepare deployment environment.
- Write project documentation.
- Publish a demonstrable MVP.

### Future Development

Potential extensions include:

- SNMP-based device monitoring.
- Authentication and role-based access control.
- Technician assignment and audit logs.
- Prometheus and Grafana integration.
- Advanced network analytics.
- Security-event analysis.
- More realistic simulated enterprise network topologies.

---

## 10. Current Project Status

**Current milestone: Initial Backend Development**

Completed:

- [x] Created the project directory structure.
- [x] Initialized the React + TypeScript + Vite frontend.
- [x] Configured the Python virtual environment.
- [x] Installed initial backend dependencies.
- [x] Created the initial FastAPI application.
- [x] Established basic root and health endpoints.

In progress:

- [ ] Complete and verify device creation endpoint.
- [ ] Implement device retrieval by ID.
- [ ] Implement device updates and deletion.
- [ ] Improve input validation.
- [ ] Design relational database schema.
- [ ] Integrate PostgreSQL.

Not yet implemented:

- Network monitoring engine.
- Historical measurement storage.
- Incident management.
- React dashboard integration.
- Docker deployment.
- Production deployment.

---

## 11. Learning Objectives

NetOps is also a practical learning project intended to consolidate concepts from Information Systems coursework and independent technical development.

The project provides hands-on experience with:

**Networking and IT Infrastructure**
- IP addressing and network protocols.
- ICMP and connectivity testing.
- Network performance measurements.
- Device management and monitoring.
- Infrastructure troubleshooting.

**Database Systems**
- Relational database design.
- Entity-relationship diagrams.
- Normalization.
- SQL queries and constraints.
- Primary and foreign keys.
- Database migrations.

**Backend Development**
- Python application architecture.
- REST APIs and HTTP.
- Input validation.
- Business logic.
- Database integration.
- Error handling and automated testing.

**Frontend Development**
- React components and state.
- TypeScript interfaces.
- API integration.
- Dashboard design.
- Data presentation.

**Infrastructure and Deployment**
- Linux fundamentals.
- Environment configuration.
- Docker and containers.
- Version control.
- Application deployment.

**Data Engineering**
- JSON and CSV processing.
- Python data structures.
- Data cleaning and validation.
- ETL workflows.
- Historical measurement analysis.

---

## 12. Project Philosophy

NetOps is being developed with an emphasis on understanding the engineering decisions behind the implementation.

The development process prioritizes:

1. Understanding the problem before writing code.
2. Designing the system before implementing individual components.
3. Learning the underlying concepts rather than blindly copying solutions.
4. Building incrementally and testing each feature.
5. Documenting technical decisions and trade-offs.
6. Maintaining realistic scope and measurable progress.

The objective is not simply to assemble a collection of technologies, but to understand how networking, databases, backend services, frontend applications, and infrastructure work together to form a functional IT operations platform.

---

## 13. Intended Outcome

The intended outcome is a functional, documented, and demonstrable IT infrastructure monitoring platform.

By completing the initial release, NetOps should demonstrate the ability to:

- Design and implement a full-stack application.
- Model and manage relational data.
- Develop backend APIs.
- Process network measurements.
- Monitor simulated infrastructure.
- Track operational incidents.
- Build an interactive frontend.
- Test and deploy a software system.

**NetOps — Connecting infrastructure visibility, network intelligence, and operational management.**

---

## Project Structure

Current planned repository structure:

```text
netops/
│
├── frontend/
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── services/
│       └── types/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── __init__.py
│   │   └── main.py
│   │
│   ├── tests/
│   ├── requirements.txt
│   └── .venv/
│
├── database/
│   └── init/
│
├── docs/
│   ├── architecture.md
│   ├── database-design.md
│   └── development-plan.md
│
├── README.md
└── .gitignore
```

*Note: The repository structure and feature descriptions will evolve as development progresses. This document distinguishes planned functionality from completed implementation.*

## Operations guide

See [the operations guide](docs/operations-guide.md) for setup, monitoring behavior and a walkthrough of the code.
