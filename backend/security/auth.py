"""Authentication, password hashing, JWT management, and RBAC dependencies."""

import hashlib
import hmac
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from backend.config import settings
from backend.database import db

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000
    ).hex()
    return f"pbkdf2_sha256$200000${salt}${dk}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, iterations_str, salt, expected_dk = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            int(iterations_str),
        ).hex()
        return hmac.compare_digest(dk, expected_dk)
    except Exception:
        return False


def create_access_token(user: Dict[str, Any]) -> Dict[str, Any]:
    """Generate a signed JWT access token with unique jti for session revocation."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    jti = str(uuid.uuid4())
    payload = {
        "sub": str(user["id"]),
        "username": user["username"],
        "role": user["role"],
        "full_name": user["full_name"],
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at.isoformat(),
        "jti": jti,
    }


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and validate a JWT access token and verify it has not been revoked."""
    try:
        payload = jwt.decode(
            token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    jti = payload.get("jti")
    if jti and db.query_one("revoked_tokens", {"jti": jti}):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been logged out. Please log in again.",
        )
    return payload


def revoke_token(jti: str) -> None:
    """Persistently revoke a token JTI on logout."""
    if not jti:
        return
    if not db.query_one("revoked_tokens", {"jti": jti}):
        db.insert_row("revoked_tokens", {"jti": jti})


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> Dict[str, Any]:
    """FastAPI dependency resolving the currently authenticated active user."""
    token: str = ""
    if credentials and credentials.credentials:
        token = credentials.credentials
    elif request.query_params.get("token"):
        token = request.query_params.get("token", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )

    payload = decode_access_token(token)
    user = db.query_one("users", {"id": int(payload["sub"])})
    if not user or not user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or does not exist.",
        )
    user["jti"] = payload.get("jti")
    return user


def require_roles(allowed_roles: List[str]) -> Callable:
    """FastAPI dependency factory enforcing role-based access control."""

    def _role_checker(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if current_user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role: {', '.join(allowed_roles)}.",
            )
        return current_user

    return _role_checker


def ensure_default_system_users() -> None:
    """
    Create operational system login accounts (admin, paramedic, hospital_staff) if missing.
    Strictly creates ONLY system staff accounts — zero sample patients or medical records.
    """
    system_accounts = [
        {
            "username": "admin",
            "email": "admin@emergencyrx.local",
            "full_name": "System Administrator",
            "role": "admin",
            "badge_or_license": "ADMIN-SYS-001",
            "password": settings.DEFAULT_ADMIN_PASSWORD,
        },
        {
            "username": "paramedic",
            "email": "paramedic@emergencyrx.local",
            "full_name": "Field Paramedic Unit",
            "role": "paramedic",
            "badge_or_license": "EMS-PARAM-101",
            "password": settings.DEFAULT_PARAMEDIC_PASSWORD,
        },
        {
            "username": "staff",
            "email": "staff@emergencyrx.local",
            "full_name": "Hospital Triage Staff",
            "role": "hospital_staff",
            "badge_or_license": "HOSP-ED-201",
            "password": settings.DEFAULT_STAFF_PASSWORD,
        },
    ]

    for acc in system_accounts:
        existing = db.query_one("users", {"username": acc["username"]})
        if not existing:
            db.insert_row(
                "users",
                {
                    "username": acc["username"],
                    "email": acc["email"],
                    "full_name": acc["full_name"],
                    "role": acc["role"],
                    "badge_or_license": acc["badge_or_license"],
                    "password_hash": hash_password(acc["password"]),
                    "is_active": 1,
                },
            )
