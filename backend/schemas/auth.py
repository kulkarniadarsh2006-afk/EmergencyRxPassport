"""Authentication and user account schemas."""

from typing import Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Login credentials payload."""

    username: str = Field(..., min_length=2, max_length=80)
    password: str = Field(..., min_length=4, max_length=128)


class UserOut(BaseModel):
    """Public user profile returned to authenticated clients."""

    id: int
    username: str
    email: str
    full_name: str
    role: str
    badge_or_license: Optional[str] = None
    is_active: bool = True


class TokenResponse(BaseModel):
    """JWT login response."""

    access_token: str
    token_type: str = "bearer"
    expires_at: str
    user: UserOut
