"""Authentication, session, and user listing routes."""

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, Request, status
from backend.database import db
from backend.schemas.auth import LoginRequest, TokenResponse, UserOut
from backend.security.audit import record_audit_log
from backend.security.auth import (
    create_access_token,
    get_current_user,
    require_roles,
    revoke_token,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request) -> TokenResponse:
    """Authenticate an authorized user and return a signed JWT token."""
    user = db.query_one("users", {"username": payload.username.strip().lower()})
    if not user:
        user = db.query_one("users", {"email": payload.username.strip().lower()})

    if not user or not verify_password(payload.password, user["password_hash"]):
        record_audit_log(
            action="LOGIN_FAILED",
            resource_type="auth",
            details=f"Failed login attempt for identifier '{payload.username}'",
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    if not user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This user account is deactivated.",
        )

    token_data = create_access_token(user)
    record_audit_log(
        action="LOGIN_SUCCESS",
        resource_type="auth",
        user=user,
        resource_id=str(user["id"]),
        details=f"User signed in with role '{user['role']}'",
        request=request,
    )

    return TokenResponse(
        access_token=token_data["access_token"],
        expires_at=token_data["expires_at"],
        user=UserOut(
            id=int(user["id"]),
            username=user["username"],
            email=user["email"],
            full_name=user["full_name"],
            role=user["role"],
            badge_or_license=user.get("badge_or_license"),
            is_active=bool(user["is_active"]),
        ),
    )


@router.post("/logout")
def logout(
    request: Request, current_user: Dict[str, Any] = Depends(get_current_user)
) -> Dict[str, str]:
    """Revoke the current JWT session token."""
    revoke_token(current_user.get("jti", ""))
    record_audit_log(
        action="LOGOUT",
        resource_type="auth",
        user=current_user,
        resource_id=str(current_user["id"]),
        details="User logged out and token revoked",
        request=request,
    )
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserOut)
def get_me(current_user: Dict[str, Any] = Depends(get_current_user)) -> UserOut:
    """Return current authenticated user profile."""
    return UserOut(
        id=int(current_user["id"]),
        username=current_user["username"],
        email=current_user["email"],
        full_name=current_user["full_name"],
        role=current_user["role"],
        badge_or_license=current_user.get("badge_or_license"),
        is_active=bool(current_user["is_active"]),
    )


@router.get("/users")
def list_users(
    current_user: Dict[str, Any] = Depends(require_roles(["admin"])),
) -> Dict[str, Any]:
    """List operational system user accounts (Administrator only)."""
    rows = db.query_all("users", order_by="id")
    users = [
        {
            "id": int(u["id"]),
            "username": u["username"],
            "email": u["email"],
            "full_name": u["full_name"],
            "role": u["role"],
            "badge_or_license": u.get("badge_or_license"),
            "is_active": bool(u.get("is_active")),
            "created_at": u.get("created_at"),
        }
        for u in rows
    ]
    return {"users": users}
