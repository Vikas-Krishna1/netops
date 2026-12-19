
from fastapi import FastAPI
from app.schemas.device import DeviceCreate

app = FastAPI(
    title="NetOps API",
    description="IT Infrastructure and Network Operations Platform",
    version="0.1.0"
)
#Temporary in-memory storage for devices
devices = []
#Define a root endpoint
@app.get("/")
def root():
    return {
        "message": "Welcome to NetOps"
    }

#Define a health check endpoint
@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }
#Define a route to get the list of devices
@app.get("/api/devices")
def get_devices():
    return devices
#Define a route to create a new device
#Use the DeviceCreate Pydantic model 
#to validate the request body
@app.post("/api/devices")
def create_device(device: DeviceCreate):
    # Convert the Pydantic model to a dictionary and append it to the devices list
    new_device= {
        "id:" :len(devices) + 1,
        "name": device.name,
        "ip_address": device.ip_address,
        "device_type": device.device_type,
        "location": device.location,
        "operating_system": device.operating_system
    }
    devices.append(new_device)
    return device