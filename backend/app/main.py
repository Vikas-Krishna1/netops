from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models import Device, Location, NetworkInterface
from app.schemas.device import DeviceCreate, DevicePatch, DeviceUpdate
from app.schemas.location import LocationCreate, LocationPatch, LocationUpdate
from app.schemas.network_interface import NetworkInterfaceCreate, NetworkInterfacePatch, NetworkInterfaceUpdate

app = FastAPI(
    title="NetOps API",
    description="IT Infrastructure and Network Operations Platform",
    version="0.1.0",
)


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
    """Retrieve all managed devices currently stored in PostgreSQL.

    Executes a `SELECT` over `Device` using the request-scoped SQLAlchemy
    session and returns all ORM rows as a list.

    Args:
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Returns:
        list[Device]: All `Device` records currently persisted in `public.devices`.
    """
    statement = select(Device)
    return db.scalars(statement).all()


@app.get("/api/db/devices/{device_id}")
def get_database_device(device_id: int, db: Session = Depends(get_db)):
    """Retrieve a single device record from PostgreSQL by primary key.

    Performs a primary-key lookup via `Session.get`. If no matching device
    exists, raises an HTTP 404 error rather than returning `null`.

    Args:
        device_id (int): Primary key ID of the target device in `public.devices`.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 404 if no device exists with `device_id`.

    Returns:
        Device: The matching `Device` ORM record.
    """
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@app.post("/api/db/devices", status_code=201)
def create_database_device(
    device: DeviceCreate,
    db: Session = Depends(get_db),
):
    """Create and persist a new device in PostgreSQL.

    Validates the request payload with `DeviceCreate`, inserts a `Device` row
    referencing `locations.id`, and commits the transaction. On database
    constraint violations (such as a nonexistent `location_id`), rolls back
    the transaction and translates `IntegrityError` into HTTP 400.

    Args:
        device (DeviceCreate): Validated creation payload including `location_id`.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 400 if PostgreSQL rejects the write due to an integrity
            or foreign-key constraint (e.g., invalid `location_id`).

    Returns:
        Device: The newly persisted and refreshed `Device` record with its
            generated `id`.
    """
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
    """Replace all mutable fields of an existing device in PostgreSQL.

    Looks up the device by `device_id`, applies every field from
    `DeviceUpdate` via `setattr`, and commits the transaction. Rolls back and
    returns HTTP 400 if the updated `location_id` violates the foreign-key
    constraint against `public.locations`.

    Args:
        device_id (int): Primary key ID of the device to replace.
        device_update (DeviceUpdate): Full replacement payload for the device.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 404 if no device exists with `device_id`.
        HTTPException: 400 if PostgreSQL rejects the update due to an
            `IntegrityError` (e.g., invalid `location_id`).

    Returns:
        Device: The updated and refreshed `Device` ORM record.
    """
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
    """Partially update an existing device in PostgreSQL.

    Extracts only fields explicitly provided in the request (`exclude_unset=True`),
    applies them to the loaded `Device` instance, and commits. Rolls back and
    returns HTTP 400 if a patched `location_id` fails foreign-key validation.

    Args:
        device_id (int): Primary key ID of the device to patch.
        device_patch (DevicePatch): Partial update payload; `operating_system`
            may be explicitly cleared while non-nullable fields reject nulls.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 404 if no device exists with `device_id`.
        HTTPException: 400 if PostgreSQL rejects the patch due to an
            `IntegrityError` (e.g., invalid `location_id`).

    Returns:
        Device: The patched and refreshed `Device` ORM record.
    """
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
    """Delete a device record from PostgreSQL by primary key.

    Fetches the target `Device` row, deletes it from the session, and commits.
    If dependent child rows (such as `network_interfaces`, `ping_measurements`,
    `device_current_status`, or `incident_devices`) still reference this
    device, rolls back and returns HTTP 409 instead of a 500 error.

    Args:
        device_id (int): Primary key ID of the device to remove.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 404 if no device exists with `device_id`.
        HTTPException: 409 if PostgreSQL blocks deletion due to referencing
            child records (`IntegrityError`).

    Returns:
        dict[str, str]: Confirmation message indicating the device was deleted.
    """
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
    """Create and persist a new physical location in PostgreSQL.

    Validates the request payload with `LocationCreate`, inserts a `Location`
    row into `public.locations`, and commits the transaction. Rolls back and
    re-raises if the database transaction fails.

    Args:
        location (LocationCreate): Validated creation payload containing
            `building_name` and `address`.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        Exception: Re-raises any database or commit failure after rolling back
            the session.

    Returns:
        Location: The newly persisted and refreshed `Location` record with its
            generated `id`.
    """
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
    """Retrieve all physical locations currently stored in PostgreSQL.

    Executes a `SELECT` over `Location` using the request-scoped SQLAlchemy
    session and returns all ORM rows as a list.

    Args:
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Returns:
        list[Location]: All `Location` records currently persisted in
            `public.locations`.
    """
    statement = select(Location)
    return db.scalars(statement).all()


@app.get("/api/db/locations/{location_id}")
def get_database_location(location_id: int, db: Session = Depends(get_db)):
    """Retrieve a single location record from PostgreSQL by primary key.

    Performs a primary-key lookup via `Session.get`. If no matching location
    exists, raises an HTTP 404 error rather than returning `null`.

    Args:
        location_id (int): Primary key ID of the target location in
            `public.locations`.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 404 if no location exists with `location_id`.

    Returns:
        Location: The matching `Location` ORM record.
    """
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
    """Replace all mutable fields of an existing location in PostgreSQL.

    Looks up the location by `location_id`, applies every field from
    `LocationUpdate` via `setattr`, and commits the transaction. Rolls back
    and re-raises if the update fails.

    Args:
        location_id (int): Primary key ID of the location to replace.
        location_update (LocationUpdate): Full replacement payload for the
            location.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 404 if no location exists with `location_id`.
        Exception: Re-raises any database or commit failure after rolling back
            the session.

    Returns:
        Location: The updated and refreshed `Location` ORM record.
    """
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
    """Delete a location record from PostgreSQL by primary key.

    Fetches the target `Location` row, deletes it from the session, and commits.
    If one or more `devices` rows still reference this location via
    `fk_device_location`, rolls back and returns HTTP 409.

    Args:
        location_id (int): Primary key ID of the location to remove.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 404 if no location exists with `location_id`.
        HTTPException: 409 if PostgreSQL blocks deletion because related
            devices exist (`IntegrityError`).

    Returns:
        dict[str, str]: Confirmation message indicating the location was deleted.
    """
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
    """Partially update an existing location in PostgreSQL.

    Extracts only fields explicitly provided in the request (`exclude_unset=True`),
    applies them to the loaded `Location` instance, and commits. Rolls back and
    re-raises if the patch fails.

    Args:
        location_id (int): Primary key ID of the location to patch.
        location_patch (LocationPatch): Partial update payload for `Location`.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 404 if no location exists with `location_id`.
        Exception: Re-raises any database or commit failure after rolling back
            the session.

    Returns:
        Location: The patched and refreshed `Location` ORM record.
    """
    location = db.get(Location, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="Location not found")

    updates = location_patch.model_dump(exclude_unset=True)
    if not updates:
     raise HTTPException(
        status_code=400,
        detail="At least one field must be provided."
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
        detail="Database integrity constraint violated."
    )
    return location
#NetworkInterface API endpoints for CRUD operations on the `NetworkInterface` model,
#interacting with the PostgreSQL database.
@app.get("/api/db/network_interfaces")
def get_database_network_interfaces(db: Session = Depends(get_db)):
    """Retrieve all network interfaces currently stored in PostgreSQL.

    Executes a `SELECT` over `NetworkInterface` using the request-scoped SQLAlchemy
    session and returns all ORM rows as a list.

    Args:
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Returns:
        list[NetworkInterface]: All `NetworkInterface` records currently persisted in
            `public.network_interfaces`.
    """
    statement = select(NetworkInterface)
    return db.scalars(statement).all()
@app.get("/api/db/network_interfaces/{interface_id}")
def get_database_network_interface(interface_id: int, db: Session = Depends(get_db)):
    """Retrieve a single network interface record from PostgreSQL by primary key.

    Performs a primary-key lookup via `Session.get`. If no matching interface
    exists, raises an HTTP 404 error rather than returning `null`.

    Args:
        interface_id (int): Primary key ID of the target network interface in
            `public.network_interfaces`.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 404 if no network interface exists with `interface_id`.
    """
    interface = db.get(NetworkInterface, interface_id)
    if interface is None:
        raise HTTPException(status_code=404, detail="Network interface not found")
    return interface
@app.post("/api/db/network_interfaces", status_code=201)
def create_database_network_interface(
    interface: NetworkInterfaceCreate,
    db: Session = Depends(get_db),
):
    """Create and persist a new network interface in PostgreSQL.

    Validates the request payload with `NetworkInterfaceCreate`, inserts a `NetworkInterface` row
    referencing `devices.id`, and commits the transaction. On database constraint violations (such as a nonexistent `device_id`), rolls back
    the transaction and translates `IntegrityError` into HTTP 400.

    Args:
        interface (NetworkInterfaceCreate): Validated creation payload including `device_id`.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 400 if PostgreSQL rejects the write due to an integrity
            or foreign-key constraint (e.g., invalid `device_id`).
    """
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
    """Replace all mutable fields of an existing network interface in PostgreSQL.

    Looks up the interface by `interface_id`, applies every field from
    `NetworkInterfaceUpdate` via `setattr`, and commits the transaction. Rolls back
    and returns HTTP 400 if the updated `device_id` violates the foreign-key
    constraint against `public.devices`.

    Args:
        interface_id (int): Primary key ID of the network interface to replace.
        interface_update (NetworkInterfaceUpdate): Full replacement payload for the
            network interface.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.
        """
    interface = db.get(NetworkInterface, interface_id)
    if interface is None:
        raise HTTPException(status_code=404, detail="Network interface not found")

    try:
        for field, value in interface_update.model_dump().items():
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
    """Partially update an existing network interface in PostgreSQL.

    Extracts only fields explicitly provided in the request (`exclude_unset=True`),
    applies them to the loaded `NetworkInterface` instance, and commits. Rolls back and
    returns HTTP 400 if a patched `device_id` fails foreign-key validation.

    Args:
        interface_id (int): Primary key ID of the network interface to patch.
        interface_patch (NetworkInterfacePatch): Partial update payload; `mac_address`
            and `ip_address` may be explicitly cleared while non-nullable fields reject nulls.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.
        """
    interface = db.get(NetworkInterface, interface_id)
    if interface is None:
        raise HTTPException(status_code=404, detail="Network interface not found")

    updates = interface_patch.model_dump(exclude_unset=True)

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
    """Delete a network interface record from PostgreSQL by primary key.

    Fetches the target `NetworkInterface` row, deletes it from the session, and commits.
    If dependent child rows still reference this interface, rolls back and returns HTTP 409.

    Args:
        interface_id (int): Primary key ID of the network interface to remove.
        db (Session): Request-scoped PostgreSQL session injected via `get_db`.

    Raises:
        HTTPException: 404 if no network interface exists with `interface_id`.
        HTTPException: 409 if PostgreSQL blocks deletion due to referencing
            child records (`IntegrityError`).

    Returns:
        dict[str, str]: Confirmation message indicating the network interface was deleted.
    """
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

