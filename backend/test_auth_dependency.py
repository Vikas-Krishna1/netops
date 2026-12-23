from fastapi.testclient import TestClient
from fastapi import Depends, FastAPI

from app.core.dependencies import get_current_user
from app.models import User

test_app = FastAPI()

@test_app.get("/protected")
def protected_route(
    current_user: User = Depends(get_current_user),
):
    return {
        "username": current_user.username,
        "role": current_user.role,
    }

client = TestClient(test_app)

# Test 1: Missing token
response = client.get("/protected")
print("Missing token:", response.status_code)

# Test 2: Invalid token
response = client.get(
    "/protected",
    headers={"Authorization": "Bearer invalid.token.value"},
)
print("Invalid token:", response.status_code)
from getpass import getpass

from app.services.auth import authenticate_user
from app.core.database import SessionLocal

password = getpass("Administrator password: ")

db = SessionLocal()

try:
    token = authenticate_user(
        db=db,
        username="vikaskrishna",
        password=password,
    )
finally:
    db.close()

if token is None:
    raise SystemExit("Login failed.")

response = client.get(
    "/protected",
    headers={"Authorization": f"Bearer {token}"},
)

print("Valid token:", response.status_code)

if response.status_code == 200:
    print("Authenticated user:", response.json())