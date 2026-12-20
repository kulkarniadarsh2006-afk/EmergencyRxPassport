"""FastAPI application entrypoint for EmergencyRx Passport."""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from backend.config import BASE_DIR, settings
from backend.database import db
from backend.routes import auth, biometric, blood_finder, dashboard, emergency, hospitals, patients, settings as settings_routes
from backend.security.auth import ensure_default_system_users
from backend.services.ml_patient_importer import (
    import_ml_patient_cases,
    import_user_registered_cases,
)

FRONTEND_DIR = BASE_DIR / "frontend"


def initialize_application() -> None:
    """Initialize relational schema and operational staff accounts (never patient data by default)."""
    db.init_schema()
    ensure_default_system_users()
    if settings.AUTO_IMPORT_ML_PATIENTS and db.count_rows("patients") == 0:
        import_user_registered_cases()
        import_ml_patient_cases()


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_application()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="Biometric-Based Emergency Medical Identification Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def disable_frontend_cache(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred.", "error": str(exc)},
    )


# Register REST API Routers
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(patients.router)
app.include_router(biometric.router)
app.include_router(emergency.router)
app.include_router(hospitals.router)
app.include_router(blood_finder.router)
app.include_router(settings_routes.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "db_mode": db.db_mode,
        "firebase_connected": db.db_mode == "firebase" and db.firestore is not None,
    }


# Serve Frontend Static Assets & Pages
if (FRONTEND_DIR / "css").exists():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
if (FRONTEND_DIR / "js").exists():
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")
if (FRONTEND_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")
if (FRONTEND_DIR / "pages").exists():
    app.mount("/pages", StaticFiles(directory=str(FRONTEND_DIR / "pages")), name="pages")
if (FRONTEND_DIR / "vendor").exists():
    app.mount("/vendor", StaticFiles(directory=str(FRONTEND_DIR / "vendor")), name="vendor")


@app.get("/")
def serve_index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/login.html")
@app.get("/login")
def serve_login():
    return FileResponse(str(FRONTEND_DIR / "login.html"))
