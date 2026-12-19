"""Field-level encryption and secure biometric template hashing utilities."""

import base64
import hashlib
from typing import Optional
from cryptography.fernet import Fernet, InvalidToken
from backend.config import settings


def _build_fernet() -> Fernet:
    """Derive or validate a Fernet key from configuration."""
    raw = settings.DATA_ENCRYPTION_KEY.encode("utf-8")
    try:
        return Fernet(raw)
    except Exception:
        digest = hashlib.sha256(raw).digest()
        return Fernet(base64.urlsafe_b64encode(digest))


_fernet = _build_fernet()


def encrypt_field(value: Optional[str]) -> Optional[str]:
    """Encrypt a plaintext string for storage at rest."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return ""
    return _fernet.encrypt(text.encode("utf-8")).decode("utf-8")


def decrypt_field(token: Optional[str]) -> str:
    """Decrypt a stored ciphertext string; returns empty string for null/blank."""
    if not token:
        return ""
    try:
        return _fernet.decrypt(token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, Exception):
        return "[DECRYPTION_ERROR]"


def hash_biometric_token(template_token: str) -> str:
    """Create a deterministic salted SHA-256 lookup hash for a biometric template token."""
    salted = f"{settings.JWT_SECRET_KEY}:{template_token}".encode("utf-8")
    return hashlib.sha256(salted).hexdigest()
