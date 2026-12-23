"""
NetOps Comprehensive Security & Audit Test Suite
==============================================

Run from the backend/ directory:

    python test_security.py

Optional non-interactive mode:

    NETOPS_ADMIN_PASSWORD="your-password" python test_security.py

Covers:
1. Argon2id password hashing + edge cases (empty, Unicode/emoji, >72 bytes)
2. PostgreSQL connectivity & least-privilege role verification
3. JWT creation, decoding, expiration, tampering, wrong secret, alg=none, bad claims
4. Live login service & /api/auth/login endpoint (valid, wrong password, unknown user,
   SQLi probe, empty/whitespace inputs, missing fields)
5. Bearer token & RBAC enforcement on an isolated test app (missing, wrong scheme,
   empty, invalid, wrong secret, lowercase scheme, inactive user, viewer 403)
6. App registration & rate-limiter 429 enforcement
7. Production hardening audit (WARN-level checks):
   - Security headers (nosniff, X-Frame-Options, Referrer-Policy, CSP, HSTS)
   - CORS configuration sanity
   - Rate-limiter storage backend (in-memory vs. Redis/shared store)
   - Static scan of app/ for potentially unsafe raw SQL patterns

Does NOT modify or delete database records. Never prints passwords or JWTs.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from getpass import getpass
from pathlib import Path
from types import SimpleNamespace

import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import settings
from app.core.database import SessionLocal, get_db
from app.core.dependencies import get_current_user
from app.core.rate_limiter import limiter
from app.core.security import hash_password, verify_password
from app.core.tokens import create_access_token, decode_access_token
from app.models import User
from app.services.auth import authenticate_user


ADMIN_USERNAME = "vikaskrishna"
RATE_LIMIT_MAX_REQUESTS = 20

passed = 0
failed = 0
warnings = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    """Record a required PASS/FAIL assertion."""
    global passed, failed
    if condition:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        suffix = f" — {detail}" if detail else ""
        print(f"FAIL  {name}{suffix}")


def audit(name: str, condition: bool, detail: str = "") -> None:
    """Record a production-hardening check as PASS or WARN (non-fatal)."""
    global passed, warnings
    if condition:
        passed += 1
        print(f"PASS  {name}")
    else:
        warnings += 1
        suffix = f" — {detail}" if detail else ""
        print(f"WARN  {name}{suffix}")


def scan_for_raw_sql_risks(app_dir: Path) -> list[str]:
    """Statically scan app/ for f-strings or concatenation inside text()/execute()."""
    findings: list[str] = []
    if not app_dir.exists():
        return findings

    risky_patterns = [
        re.compile(r'text\(\s*f["\']'),
        re.compile(r'execute\(\s*f["\']'),
        re.compile(r'text\(\s*["\'].*["\']\s*\+'),
        re.compile(r'execute\(\s*["\'].*["\']\s*\+'),
    ]

    for py_file in app_dir.rglob("*.py"):
        try:
            content = py_file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(content.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            for pat in risky_patterns:
                if pat.search(line):
                    findings.append(f"{py_file}:{lineno}: {stripped[:100]}")
                    break
    return findings


def main() -> int:
    print("\n=== NetOps Security & Hardening Tests ===\n")

    # ------------------------------------------------------------
    # 1. Password hashing + edge cases
    # ------------------------------------------------------------
    test_password = "NetOps-Temporary-Test-Password-123!"
    hashed = hash_password(test_password)
    check("Argon2id hash generated", hashed.startswith("$argon2id$"))
    check("Correct password verifies", verify_password(test_password, hashed))
    check(
        "Incorrect password is rejected",
        not verify_password("Definitely-Wrong-Password!", hashed),
    )
    check("Stored hash is not plaintext", hashed != test_password)

    empty_hash = hash_password("")
    check(
        "Argon2id hashes/verifies empty password safely",
        verify_password("", empty_hash) and not verify_password(" ", empty_hash),
    )

    unicode_pw = "NetOps-🔒-Pässwörd-日本語-2026!"
    unicode_hash = hash_password(unicode_pw)
    check(
        "Argon2id handles Unicode/emoji passwords",
        verify_password(unicode_pw, unicode_hash)
        and not verify_password("NetOps-Pässwörd-2026!", unicode_hash),
    )

    long_prefix = "A" * 100
    long_hash = hash_password(long_prefix + "1")
    check(
        "Argon2id does not truncate passwords past 72 bytes",
        verify_password(long_prefix + "1", long_hash)
        and not verify_password(long_prefix + "2", long_hash),
    )

    # ------------------------------------------------------------
    # 2. PostgreSQL connectivity & least privilege
    # ------------------------------------------------------------
    db = SessionLocal()
    try:
        db_user = db.execute(
            text(
                """
                SELECT
                    current_user AS database_user,
                    current_database() AS database_name,
                    has_schema_privilege(current_user, 'public', 'CREATE')
                        AS can_create_in_public
                """
            )
        ).mappings().one()

        check("PostgreSQL connection works", bool(db_user["database_name"]))
        check(
            "Application connects as netops_app",
            db_user["database_user"] == "netops_app",
            f"Connected role: {db_user['database_user']}",
        )
        check(
            "Application role cannot create public-schema objects",
            db_user["can_create_in_public"] is False,
        )

        admin = db.query(User).filter(User.username == ADMIN_USERNAME).one_or_none()
        check("Administrator account exists", admin is not None)

        if admin is None:
            print("\nCannot run login/JWT user tests without the bootstrap admin.")
            return 1

        check("Administrator account is active", admin.is_active)
        check("Administrator role is admin", admin.role == "admin")
        check(
            "Administrator password hash uses Argon2id",
            admin.hashed_password.startswith("$argon2id$"),
        )
        admin_id = admin.id
    finally:
        db.close()

    # ------------------------------------------------------------
    # 3. JWT integrity & attack edge cases
    # ------------------------------------------------------------
    token = create_access_token(user_id=admin_id, role="admin")
    check("JWT has three segments", token.count(".") == 2)

    payload = decode_access_token(token)
    check("JWT decodes successfully", payload.get("sub") == str(admin_id))
    check("JWT contains role claim", payload.get("role") == "admin")
    check("JWT contains expiration", "exp" in payload)

    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    try:
        decode_access_token(tampered)
        tamper_rejected = False
    except jwt.InvalidTokenError:
        tamper_rejected = True
    check("Tampered JWT is rejected", tamper_rejected)

    expired_token = jwt.encode(
        {
            "sub": str(admin_id),
            "role": "admin",
            "iat": datetime.now(timezone.utc) - timedelta(hours=2),
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    try:
        decode_access_token(expired_token)
        expired_rejected = False
    except jwt.ExpiredSignatureError:
        expired_rejected = True
    check("Expired JWT is rejected", expired_rejected)

    wrong_secret_token = jwt.encode(
        {
            "sub": str(admin_id),
            "role": "admin",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
        },
        "completely-different-secret-key-for-testing-only",
        algorithm=settings.JWT_ALGORITHM,
    )
    try:
        decode_access_token(wrong_secret_token)
        wrong_secret_rejected = False
    except jwt.InvalidTokenError:
        wrong_secret_rejected = True
    check("JWT signed with wrong secret is rejected", wrong_secret_rejected)

    alg_none_token = jwt.encode(
        {
            "sub": str(admin_id),
            "role": "admin",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
        },
        key=None,
        algorithm="none",
    )
    try:
        decode_access_token(alg_none_token)
        alg_none_rejected = False
    except jwt.InvalidTokenError:
        alg_none_rejected = True
    check("Unsigned JWT (alg=none) is rejected", alg_none_rejected)

    # ------------------------------------------------------------
    # 4. Login service & HTTP endpoint
    # ------------------------------------------------------------
    password = os.getenv("NETOPS_ADMIN_PASSWORD") or getpass(
        "\nEnter administrator password for live login test: "
    )

    db = SessionLocal()
    try:
        login_token = authenticate_user(
            db=db,
            username=ADMIN_USERNAME,
            password=password,
        )
    finally:
        db.close()
    check("Correct administrator credentials authenticate", login_token is not None)

    bad_db = SessionLocal()
    try:
        bad_password_token = authenticate_user(
            db=bad_db,
            username=ADMIN_USERNAME,
            password="Definitely-Wrong-Password!",
        )
    finally:
        bad_db.close()
    check("Incorrect administrator password is rejected", bad_password_token is None)

    unknown_db = SessionLocal()
    try:
        unknown_user_token = authenticate_user(
            db=unknown_db,
            username="nonexistent_netops_user_check",
            password="Definitely-Wrong-Password!",
        )
    finally:
        unknown_db.close()
    check("Unknown username is rejected by auth service", unknown_user_token is None)

    from app.main import app as netops_app

    login_client = TestClient(netops_app)

    good_response = login_client.post(
        "/api/auth/login",
        json={"username": ADMIN_USERNAME, "password": password},
    )
    check(
        "Login endpoint returns 200 for correct credentials",
        good_response.status_code == 200,
    )
    if good_response.status_code == 200:
        login_body = good_response.json()
        check(
            "Login endpoint returns bearer token",
            login_body.get("token_type") == "bearer"
            and isinstance(login_body.get("access_token"), str)
            and login_body["access_token"].count(".") == 2,
        )

    bad_response = login_client.post(
        "/api/auth/login",
        json={"username": ADMIN_USERNAME, "password": "Definitely-Wrong-Password!"},
    )
    check("Login endpoint returns 401 for wrong password", bad_response.status_code == 401)

    unknown_response = login_client.post(
        "/api/auth/login",
        json={"username": "nonexistent_netops_user_check", "password": "Definitely-Wrong-Password!"},
    )
    check(
        "Login endpoint returns 401 for unknown username",
        unknown_response.status_code == 401,
    )

    sqli_response = login_client.post(
        "/api/auth/login",
        json={"username": "' OR 1=1 --", "password": "anything"},
    )
    check(
        "SQL injection attempt in username is rejected (401)",
        sqli_response.status_code == 401,
    )

    empty_creds_response = login_client.post(
        "/api/auth/login",
        json={"username": "", "password": ""},
    )
    check(
        "Empty username/password is rejected (401 or 422)",
        empty_creds_response.status_code in (401, 422),
    )

    whitespace_user_response = login_client.post(
        "/api/auth/login",
        json={"username": "   ", "password": "Definitely-Wrong-Password!"},
    )
    check(
        "Whitespace-only username is rejected (401 or 422)",
        whitespace_user_response.status_code in (401, 422),
    )

    missing_fields_response = login_client.post(
        "/api/auth/login",
        json={"username": ADMIN_USERNAME},
    )
    check(
        "Login missing password field returns 422",
        missing_fields_response.status_code == 422,
    )

    # ------------------------------------------------------------
    # 5. Isolated Bearer-token & RBAC tests
    # ------------------------------------------------------------
    test_app = FastAPI()

    @test_app.get("/protected")
    def protected(current_user: User = Depends(get_current_user)):
        return {"username": current_user.username, "role": current_user.role}

    @test_app.get("/admin-only")
    def admin_only(current_user: User = Depends(get_current_user)):
        if current_user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required.")
        return {"ok": True}

    client = TestClient(test_app)

    check("Missing bearer token returns 401", client.get("/protected").status_code == 401)
    check(
        "Non-Bearer Authorization scheme returns 401",
        client.get("/protected", headers={"Authorization": "Basic dXNlcjpwYXNz"}).status_code == 401,
    )
    check(
        "Empty Bearer token returns 401",
        client.get("/protected", headers={"Authorization": "Bearer "}).status_code == 401,
    )
    check(
        "Invalid bearer token returns 401",
        client.get("/protected", headers={"Authorization": "Bearer invalid.token.value"}).status_code == 401,
    )
    check(
        "Protected route rejects JWT signed with wrong secret (401)",
        client.get("/protected", headers={"Authorization": f"Bearer {wrong_secret_token}"}).status_code == 401,
    )

    missing_sub_token = jwt.encode(
        {
            "role": "admin",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    check(
        "JWT missing 'sub' claim returns 401",
        client.get("/protected", headers={"Authorization": f"Bearer {missing_sub_token}"}).status_code == 401,
    )

    bad_sub_token = jwt.encode(
        {
            "sub": "not-an-integer",
            "role": "admin",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    check(
        "JWT with non-integer 'sub' claim returns 401",
        client.get("/protected", headers={"Authorization": f"Bearer {bad_sub_token}"}).status_code == 401,
    )

    if login_token:
        valid = client.get("/protected", headers={"Authorization": f"Bearer {login_token}"})
        check("Valid bearer token returns 200", valid.status_code == 200)
        if valid.status_code == 200:
            body = valid.json()
            check(
                "Protected route returns current database user",
                body.get("username") == ADMIN_USERNAME and body.get("role") == "admin",
            )
        check(
            "Admin role allowed on admin-only route",
            client.get("/admin-only", headers={"Authorization": f"Bearer {login_token}"}).status_code == 200,
        )
        lowercase_bearer = client.get(
            "/protected",
            headers={"Authorization": f"bearer {login_token}"},
        )
        check(
            "Lowercase 'bearer' scheme handled cleanly (200 or 401)",
            lowercase_bearer.status_code in (200, 401),
        )
    else:
        check("Valid bearer token returns 200", False, "Login did not succeed")
        check("Admin role allowed on admin-only route", False, "Login did not succeed")

    class FakeDB:
        def __init__(self, user):
            self.user = user

        def scalar(self, statement):
            return self.user

    inactive_user = SimpleNamespace(id=admin_id, username=ADMIN_USERNAME, role="admin", is_active=False)
    test_app.dependency_overrides[get_db] = lambda: FakeDB(inactive_user)
    inactive_token = create_access_token(user_id=admin_id, role="admin")
    check(
        "Inactive account returns 401",
        client.get("/protected", headers={"Authorization": f"Bearer {inactive_token}"}).status_code == 401,
    )

    viewer_user = SimpleNamespace(id=admin_id, username="viewer_test", role="viewer", is_active=True)
    test_app.dependency_overrides[get_db] = lambda: FakeDB(viewer_user)
    viewer_token = create_access_token(user_id=admin_id, role="viewer")
    check(
        "Non-admin role gets 403 on admin-only route",
        client.get("/admin-only", headers={"Authorization": f"Bearer {viewer_token}"}).status_code == 403,
    )

    test_app.dependency_overrides.clear()
    client.close()

    # ------------------------------------------------------------
    # 6. Production Hardening Audit (WARN = review/configure next)
    # ------------------------------------------------------------
    print("\n--- Production Hardening Audit ---")

    health_resp = login_client.get("/health")
    headers = {k.lower(): v for k, v in health_resp.headers.items()}

    audit(
        "Header X-Content-Type-Options: nosniff",
        headers.get("x-content-type-options", "").lower() == "nosniff",
        "Missing or not set to 'nosniff'",
    )
    audit(
        "Header X-Frame-Options present",
        "x-frame-options" in headers,
        "Consider setting 'DENY'",
    )
    audit(
        "Header Referrer-Policy present",
        "referrer-policy" in headers,
        "Consider setting 'strict-origin-when-cross-origin'",
    )
    audit(
        "Header Content-Security-Policy present",
        "content-security-policy" in headers,
        "Consider setting \"default-src 'none'; frame-ancestors 'none'\"",
    )
    audit(
        "Header Strict-Transport-Security present",
        "strict-transport-security" in headers,
        "Enable once deployed behind HTTPS",
    )

    cors_resp = login_client.options(
        "/health",
        headers={
            "Origin": "https://evil-example.invalid",
            "Access-Control-Request-Method": "GET",
        },
    )
    acao = cors_resp.headers.get("access-control-allow-origin", "")
    acac = cors_resp.headers.get("access-control-allow-credentials", "").lower()
    audit(
        "CORS does not combine '*' with credentials",
        not (acao == "*" and acac == "true"),
        "Wildcard origin with Allow-Credentials is unsafe",
    )
    audit(
        "CORS rejects untrusted origin",
        acao != "https://evil-example.invalid" and acao != "*",
        f"Received ACAO={acao!r}",
    )

    storage = getattr(limiter, "_storage", None)
    storage_name = type(storage).__name__ if storage is not None else "unknown"
    audit(
        "Rate limiter uses shared storage (not in-memory)",
        "Memory" not in storage_name and storage is not None,
        f"Detected storage: {storage_name} (switch to Redis for multi-worker prod)",
    )

    raw_sql_findings = scan_for_raw_sql_risks(Path(__file__).resolve().parent / "app")
    audit(
        "Static scan found no f-string/concat SQL in app/",
        len(raw_sql_findings) == 0,
        f"{len(raw_sql_findings)} potential finding(s): {raw_sql_findings[:3]}",
    )

    # ------------------------------------------------------------
    # 7. App registration & rate-limiter 429 enforcement (run last)
    # ------------------------------------------------------------
    print("\n--- Registration & Rate Limit ---")

    paths = set(netops_app.openapi()["paths"].keys())
    check("Login endpoint is registered", "/api/auth/login" in paths)
    check(
        "Rate limiter is attached to app state",
        getattr(netops_app.state, "limiter", None) is limiter,
    )

    rate_limited = False
    for _ in range(RATE_LIMIT_MAX_REQUESTS):
        resp = login_client.post(
            "/api/auth/login",
            json={
                "username": "nonexistent_netops_user_check",
                "password": "Definitely-Wrong-Password!",
            },
        )
        if resp.status_code == 429:
            rate_limited = True
            break
    check(
        "Login endpoint enforces rate limit (429)",
        rate_limited,
        f"Did not receive 429 within {RATE_LIMIT_MAX_REQUESTS} attempts",
    )

    login_client.close()

    print("\n=== Summary ===")
    print(f"Passed:   {passed}")
    print(f"Failed:   {failed}")
    print(f"Warnings: {warnings}")
    print(f"Total:    {passed + failed + warnings}")

    if failed:
        print("\nSome required checks failed. Review the FAIL lines; do not share secrets.")
        return 1

    print("\nAll required checks passed. Review any WARN lines before production deployment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())