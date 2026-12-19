"""REST API routes for Emergency Blood Finder (GPS/Places, Time API, Inventory & Request Tracking)."""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from backend.schemas.blood_finder import (
    BloodBankContactLogRequest,
    BloodBankCreateRequest,
    BloodInventoryBatchUpdate,
    BloodRequestCreate,
    BloodRequestStatusUpdate,
)
from backend.security.auth import get_current_user, require_roles
from backend.services.blood_finder_service import (
    create_blood_request,
    get_blood_request_detail,
    list_blood_requests,
    list_registered_blood_banks,
    log_blood_bank_contact,
    register_blood_bank,
    search_nearby_blood_banks,
    update_blood_bank_inventory,
    update_blood_request_status,
)
from backend.services.blood_inventory_provider import blood_inventory_provider
from backend.services.geo_time_service import (
    detect_network_location,
    geocode_location,
    get_synchronized_time,
    reverse_geocode,
)

router = APIRouter(prefix="/api/blood-finder", tags=["Emergency Blood Finder"])


@router.get("/time")
def get_blood_finder_time(
    tz: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return authoritative synchronized time for blood request and stock timestamps."""
    return get_synchronized_time(tz)


@router.get("/integration-status")
def get_inventory_integration_status(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return connectivity status for e-RaktKosh / authorized blood stock APIs."""
    return blood_inventory_provider.get_integration_status()


@router.get("/geocode")
def geocode_blood_finder_location(
    q: str = Query(..., min_length=2),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Convert an accident address or city query into real GPS coordinates."""
    try:
        return geocode_location(q)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Geocoding provider error: {exc}") from exc


@router.get("/reverse-geocode")
def reverse_geocode_coordinates(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Convert browser GPS coordinates into a real street/city address."""
    return reverse_geocode(lat, lon)


@router.get("/detect-location")
def detect_current_network_location(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Fallback network location detection if browser geolocation is denied or unavailable."""
    try:
        return detect_network_location()
    except LookupError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/nearby")
def get_nearby_blood_banks(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
    radius_km: float = Query(default=25.0, ge=1.0, le=100.0),
    q: str = Query(default=""),
    component: Optional[str] = Query(default=None),
    blood_group: Optional[str] = Query(default=None),
    include_live_map: bool = Query(default=True),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Find registered and live-map nearby blood banks sorted nearest-first by distance."""
    return search_nearby_blood_banks(
        lat=lat,
        lon=lon,
        radius_km=radius_km,
        query=q,
        component=component,
        blood_group=blood_group,
        include_live_map=include_live_map,
    )


@router.get("/blood-banks")
def get_registered_blood_banks(
    lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lon: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """List locally registered blood banks (starts completely empty)."""
    banks = list_registered_blood_banks(ref_lat=lat, ref_lon=lon)
    return {"blood_banks": banks, "total": len(banks)}


@router.post("/blood-banks", status_code=status.HTTP_201_CREATED)
def create_registered_blood_bank(
    payload: BloodBankCreateRequest,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin", "hospital_staff"])),
) -> Dict[str, Any]:
    """Register a blood bank facility into the EmergencyRx directory."""
    return register_blood_bank(payload=payload, current_user=current_user, request=request)


@router.post("/blood-banks/{bank_id}/inventory")
def update_bank_blood_inventory(
    bank_id: int,
    payload: BloodInventoryBatchUpdate,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin", "hospital_staff"])),
) -> Dict[str, Any]:
    """Update explicit blood component inventory with verification status and data source."""
    return update_blood_bank_inventory(
        bank_id=bank_id, payload=payload, current_user=current_user, request=request
    )


@router.get("/requests")
def get_all_blood_requests(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """List all emergency blood requests (starts completely empty)."""
    rows = list_blood_requests()
    return {"requests": rows, "total": len(rows)}


@router.post("/requests", status_code=status.HTTP_201_CREATED)
def create_emergency_blood_request(
    payload: BloodRequestCreate,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Create a tracked emergency blood coordination request."""
    return create_blood_request(payload=payload, current_user=current_user, request=request)


@router.get("/requests/{request_id}")
def get_single_blood_request(
    request_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Retrieve blood request details, contacted banks, and status timeline."""
    return get_blood_request_detail(request_id)


@router.post("/requests/{request_id}/contacts", status_code=status.HTTP_201_CREATED)
def add_blood_bank_contact_log(
    request_id: int,
    payload: BloodBankContactLogRequest,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Log contacting a blood bank, its phone response, and confirmed availability."""
    return log_blood_bank_contact(
        request_id=request_id, payload=payload, current_user=current_user, request=request
    )


@router.patch("/requests/{request_id}/status")
def patch_blood_request_status(
    request_id: int,
    payload: BloodRequestStatusUpdate,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Update emergency blood request coordination status."""
    return update_blood_request_status(
        request_id=request_id, payload=payload, current_user=current_user, request=request
    )
