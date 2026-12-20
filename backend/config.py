"""Environment-based application configuration for EmergencyRx Passport."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    """Application settings loaded from environment variables."""

    APP_NAME: str = os.getenv("APP_NAME", "EmergencyRx Passport")
    APP_ENV: str = os.getenv("APP_ENV", "development")
    HOST: str = os.getenv("HOST", "127.0.0.1")
    PORT: int = int(os.getenv("PORT", "8000"))

    JWT_SECRET_KEY: str = os.getenv(
        "JWT_SECRET_KEY", "dev-emergencyrx-passport-jwt-secret-key-9f3a8c2b1d4e7065"
    )
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))

    DATA_ENCRYPTION_KEY: str = os.getenv(
        "DATA_ENCRYPTION_KEY", "r4H7yN2kP9xQ5mW8vB3cZ6tL1jF0dG4sA9eU2iO5pKw="
    )

    DB_MODE: str = os.getenv("DB_MODE", "sqlite").lower()
    SQLITE_DB_PATH: str = str(
        (BASE_DIR / os.getenv("SQLITE_DB_PATH", "database/emergencyrx.db")).resolve()
    )

    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").strip()
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    FIREBASE_CREDENTIALS_PATH: str = os.getenv("FIREBASE_CREDENTIALS_PATH", "").strip()
    FIREBASE_SERVICE_ACCOUNT_JSON: str = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    FIREBASE_PROJECT_ID: str = os.getenv("FIREBASE_PROJECT_ID", "").strip()

    BIOMETRIC_SDK_ENDPOINT: str = os.getenv("BIOMETRIC_SDK_ENDPOINT", "").strip()

    DEFAULT_ADMIN_PASSWORD: str = os.getenv(
        "DEFAULT_ADMIN_PASSWORD", "Admin@EmergencyRx2026"
    )
    DEFAULT_PARAMEDIC_PASSWORD: str = os.getenv(
        "DEFAULT_PARAMEDIC_PASSWORD", "Paramedic@EmergencyRx2026"
    )
    DEFAULT_STAFF_PASSWORD: str = os.getenv(
        "DEFAULT_STAFF_PASSWORD", "Staff@EmergencyRx2026"
    )

    # Runtime toggleable testing sandbox flag (always disabled by default)
    TESTING_MODE_ENABLED: bool = (
        os.getenv("TESTING_MODE_ENABLED", "false").lower() == "true"
    )
    # Optional import of user-provided ML case histories (disabled by default on local launch)
    AUTO_IMPORT_ML_PATIENTS: bool = (
        os.getenv("AUTO_IMPORT_ML_PATIENTS", "false").lower() == "true"
    )

    # Optional server-side keys for Maps / Time / Authorized Blood Inventory Sync (never exposed to frontend)
    GOOGLE_MAPS_API_KEY: str = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    ERAKTKOSH_API_URL: str = os.getenv("ERAKTKOSH_API_URL", "").strip()
    ERAKTKOSH_API_KEY: str = os.getenv("ERAKTKOSH_API_KEY", "").strip()
    BLOOD_FINDER_TIMEZONE: str = os.getenv("BLOOD_FINDER_TIMEZONE", "Asia/Kolkata").strip()


settings = Settings()
