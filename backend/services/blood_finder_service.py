"""Business logic & database service for the Emergency Blood Finder module."""

import json
import uuid
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status
from backend.database import db
from backend.schemas.blood_finder import (
    BloodBankContactLogRequest,
    BloodBankCreateRequest,
    BloodInventoryBatchUpdate,
    BloodRequestCreate,
    BloodRequestStatusUpdate,
)
from backend.security.audit import record_audit_log
from backend.services.blood_inventory_provider import blood_inventory_provider
from backend.services.geo_time_service import (
    find_nearby_live_blood_banks,
    get_synchronized_time,
    haversine_km,
)


def _generate_uid(prefix: str) -> str:
    return f"{prefix}-2026-{uuid.uuid4().hex[:6].upper()}"


def _format_registered_bank(
    bank: Dict[str, Any],
    ref_lat: Optional[float] = None,
    ref_lon: Optional[float] = None,
    filter_component: Optional[str] = None,
    filter_blood_group: Optional[str] = None,
) -> Dict[str, Any]:
    inv_rows = db.query_all("blood_inventory", filters={"blood_bank_id": bank["id"]})
    try:
        comps = json.loads(bank.get("available_components_json") or "[]")
    except Exception:
        comps = []

    matching_inv = inv_rows
    if filter_component:
        matching_inv = [r for r in matching_inv if r["component"] == filter_component]
    if filter_blood_group:
        matching_inv = [r for r in matching_inv if r["blood_group"] == filter_blood_group]

    verified_rows = [r for r in matching_inv if int(r.get("is_verified") or 0) == 1]
    latest_ts = max((r.get("last_updated_at") or "" for r in inv_rows), default=None)

    if verified_rows:
        avail_status = "Verified Stock Recorded"
        stock_confirmed = True
    elif inv_rows:
        avail_status = "Reported Stock (Requires Phone Confirmation)"
        stock_confirmed = False
    else:
        avail_status = "Availability not verified"
        stock_confirmed = False

    dist_km: Optional[float] = None
    if ref_lat is not None and ref_lon is not None:
        dist_km = haversine_km(ref_lat, ref_lon, float(bank["latitude"]), float(bank["longitude"]))

    return {
        "id": bank["id"],
        "record_origin": "registered_database",
        "blood_bank_id": bank["id"],
        "external_place_id": None,
        "bank_uid": bank["bank_uid"],
        "name": bank["name"],
        "address": bank["address"],
        "city": bank.get("city") or "",
        "state": bank.get("state") or "",
        "latitude": float(bank["latitude"]),
        "longitude": float(bank["longitude"]),
        "distance_km": dist_km,
        "contact_number": bank["contact_number"],
        "alternate_contact": bank.get("alternate_contact") or "",
        "operating_hours": bank.get("operating_hours") or "Hours not specified",
        "available_components": comps,
        "blood_group_stock": inv_rows,
        "stock_confirmed": stock_confirmed,
        "availability_status": avail_status,
        "last_stock_update": latest_ts,
        "verification_status": bank.get("verification_status", "Registered"),
        "data_source": bank.get("data_source", "Manual Registration"),
        "license_number": bank.get("license_number") or "",
    }


def register_blood_bank(
    payload: BloodBankCreateRequest,
    current_user: Dict[str, Any],
    request: Any = None,
) -> Dict[str, Any]:
    now_iso = get_synchronized_time()["timestamp"]
    row = db.insert_row(
        "blood_banks",
        {
            "bank_uid": _generate_uid("BB"),
            "name": payload.name.strip(),
            "address": payload.address.strip(),
            "city": (payload.city or "").strip(),
            "state": (payload.state or "").strip(),
            "latitude": float(payload.latitude),
            "longitude": float(payload.longitude),
            "contact_number": payload.contact_number.strip(),
            "alternate_contact": (payload.alternate_contact or "").strip(),
            "operating_hours": payload.operating_hours.strip(),
            "available_components_json": json.dumps(payload.available_components),
            "verification_status": payload.verification_status,
            "data_source": payload.data_source.strip(),
            "license_number": (payload.license_number or "").strip(),
            "is_active": 1,
            "created_by": current_user["id"],
            "created_at": now_iso,
            "updated_at": now_iso,
        },
    )
    record_audit_log(
        action="BLOOD_BANK_REGISTERED",
        resource_type="blood_bank",
        user=current_user,
        resource_id=row["bank_uid"],
        details=f"Registered blood bank '{row['name']}'",
        request=request,
    )
    return _format_registered_bank(row)


def list_registered_blood_banks(
    ref_lat: Optional[float] = None,
    ref_lon: Optional[float] = None,
) -> List[Dict[str, Any]]:
    banks = db.query_all("blood_banks", filters={"is_active": 1}, order_by="created_at", desc=True)
    formatted = [_format_registered_bank(b, ref_lat=ref_lat, ref_lon=ref_lon) for b in banks]
    if ref_lat is not None and ref_lon is not None:
        formatted.sort(key=lambda b: b["distance_km"] if b["distance_km"] is not None else 999999.0)
    return formatted


def update_blood_bank_inventory(
    bank_id: int,
    payload: BloodInventoryBatchUpdate,
    current_user: Dict[str, Any],
    request: Any = None,
) -> Dict[str, Any]:
    bank = db.query_one("blood_banks", {"id": bank_id})
    if not bank:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blood bank not found.")

    sync_ts = get_synchronized_time()["timestamp"]
    updated_count = 0
    for item in payload.items:
        existing = db.query_one(
            "blood_inventory",
            {
                "blood_bank_id": bank_id,
                "blood_group": item.blood_group,
                "component": item.component,
            },
        )
        fields = {
            "units_available": int(item.units_available),
            "is_verified": 1 if item.is_verified else 0,
            "data_source": item.data_source.strip(),
            "last_updated_at": sync_ts,
        }
        if existing:
            db.update_rows("blood_inventory", {"id": existing["id"]}, fields)
        else:
            db.insert_row(
                "blood_inventory",
                {
                    "blood_bank_id": bank_id,
                    "blood_group": item.blood_group,
                    "component": item.component,
                    **fields,
                },
            )
        updated_count += 1

    # Also ensure available_components_json reflects components explicitly reported
    all_inv = db.query_all("blood_inventory", filters={"blood_bank_id": bank_id})
    comps_present = sorted({r["component"] for r in all_inv if int(r["units_available"]) > 0})
    db.update_rows(
        "blood_banks",
        {"id": bank_id},
        {"available_components_json": json.dumps(comps_present), "updated_at": sync_ts},
    )

    record_audit_log(
        action="BLOOD_INVENTORY_UPDATED",
        resource_type="blood_bank",
        user=current_user,
        resource_id=bank["bank_uid"],
        details=f"Updated {updated_count} inventory item(s) at {sync_ts}",
        request=request,
    )
    refreshed = db.query_one("blood_banks", {"id": bank_id})
    return _format_registered_bank(refreshed)


def search_nearby_blood_banks(
    lat: float,
    lon: float,
    radius_km: float = 25.0,
    query: str = "",
    component: Optional[str] = None,
    blood_group: Optional[str] = None,
    include_live_map: bool = True,
) -> Dict[str, Any]:
    """
    Combine locally registered blood banks (with any verified inventory) AND real
    live-map blood banks within `radius_km`, deduplicated and sorted strictly by distance.
    """
    time_sync = get_synchronized_time()
    q_lower = (query or "").strip().lower()

    reg_all = db.query_all("blood_banks", filters={"is_active": 1})
    reg_formatted = [
        _format_registered_bank(
            b,
            ref_lat=lat,
            ref_lon=lon,
            filter_component=component or None,
            filter_blood_group=blood_group or None,
        )
        for b in reg_all
    ]

    # Filter registered banks by radius (unless user explicitly filtered by text query)
    combined: List[Dict[str, Any]] = []
    for b in reg_formatted:
        if q_lower and q_lower not in f"{b['name']} {b['address']} {b['city']}".lower():
            continue
        if not q_lower and b["distance_km"] is not None and b["distance_km"] > radius_km:
            continue
        combined.append(b)

    live_meta = {"provider": "None (Disabled)", "warning": "", "blood_banks": []}
    if include_live_map:
        live_meta = find_nearby_live_blood_banks(lat=lat, lon=lon, radius_km=radius_km, limit=25)
        for lb in live_meta["blood_banks"]:
            if q_lower and q_lower not in f"{lb['name']} {lb['address']}".lower():
                continue
            # Deduplicate against locally registered blood banks within 150m or same name
            dup = any(
                (
                    rb["name"].lower().strip() == lb["name"].lower().strip()
                    or haversine_km(rb["latitude"], rb["longitude"], lb["latitude"], lb["longitude"]) < 0.15
                )
                for rb in combined
            )
            if not dup:
                combined.append(lb)

    combined.sort(key=lambda x: x["distance_km"] if x["distance_km"] is not None else 999999.0)

    return {
        "search_center": {"latitude": lat, "longitude": lon, "radius_km": radius_km},
        "time_sync": time_sync,
        "map_provider": live_meta["provider"],
        "map_warning": live_meta["warning"],
        "inventory_integration": blood_inventory_provider.get_integration_status(),
        "total_results": len(combined),
        "registered_count": sum(1 for b in combined if b["record_origin"] == "registered_database"),
        "live_directory_count": sum(1 for b in combined if b["record_origin"] == "live_map_directory"),
        "blood_banks": combined,
        "safety_notice": (
            "Location discovery does not confirm blood stock or transfusion compatibility. "
            "Always call the blood bank and verify cross-match compatibility via qualified medical staff."
        ),
    }


def create_blood_request(
    payload: BloodRequestCreate,
    current_user: Dict[str, Any],
    request: Any = None,
) -> Dict[str, Any]:
    sync_ts = get_synchronized_time()["timestamp"]

    patient_uid = ""
    patient_name = ""
    blood_group = "Unverified / Unknown"
    blood_group_verified = 0

    if payload.patient_id is not None:
        patient = db.query_one("patients", {"id": payload.patient_id})
        if not patient:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
        patient_uid = patient["patient_uid"]
        patient_name = patient["full_name"]
        # STRICT SAFETY RULE: ONLY show patient's blood group if BOTH recorded AND verified!
        if int(patient.get("blood_group_verified") or 0) == 1 and patient.get("blood_group") not in {None, "", "Unknown"}:
            blood_group = patient["blood_group"]
            blood_group_verified = 1
        else:
            blood_group = "Unverified / Unknown"
            blood_group_verified = 0

    paramedic_name = (payload.requesting_paramedic or "").strip() or current_user["full_name"]
    req_row = db.insert_row(
        "blood_requests",
        {
            "request_uid": _generate_uid("BRQ"),
            "patient_id": payload.patient_id,
            "patient_uid": patient_uid,
            "patient_name": patient_name,
            "patient_blood_group": blood_group,
            "blood_group_verified": blood_group_verified,
            "required_component": payload.required_component,
            "required_quantity": int(payload.required_quantity),
            "accident_location": payload.accident_location.strip(),
            "accident_latitude": payload.accident_latitude,
            "accident_longitude": payload.accident_longitude,
            "requesting_hospital": (payload.requesting_hospital or "").strip(),
            "requesting_paramedic": paramedic_name,
            "request_priority": payload.request_priority,
            "status": "Pending",
            "notes": (payload.notes or "").strip(),
            "created_by": current_user["id"],
            "created_at": sync_ts,
            "updated_at": sync_ts,
        },
    )

    db.insert_row(
        "blood_request_updates",
        {
            "blood_request_id": req_row["id"],
            "previous_status": None,
            "new_status": "Pending",
            "update_note": "Emergency blood coordination request created. Compatibility and unit release require blood bank & physician confirmation.",
            "updated_by_user_id": current_user["id"],
            "updated_by_name": current_user["full_name"],
            "created_at": sync_ts,
        },
    )

    record_audit_log(
        action="BLOOD_REQUEST_CREATED",
        resource_type="blood_request",
        user=current_user,
        resource_id=req_row["request_uid"],
        details=f"Requested {req_row['required_quantity']} unit(s) {req_row['required_component']} (priority: {req_row['request_priority']})",
        request=request,
    )
    return get_blood_request_detail(req_row["id"])


def list_blood_requests() -> List[Dict[str, Any]]:
    rows = db.query_all("blood_requests", order_by="created_at", desc=True)
    enriched: List[Dict[str, Any]] = []
    for r in rows:
        contacts = db.query_all("blood_bank_contacts", filters={"blood_request_id": r["id"]}, order_by="contacted_at", desc=True)
        enriched.append({**r, "contact_count": len(contacts), "contacts": contacts})
    return enriched


def get_blood_request_detail(request_id: int) -> Dict[str, Any]:
    req = db.query_one("blood_requests", {"id": request_id})
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blood request not found.")
    contacts = db.query_all("blood_bank_contacts", filters={"blood_request_id": request_id}, order_by="contacted_at", desc=True)
    updates = db.query_all("blood_request_updates", filters={"blood_request_id": request_id}, order_by="created_at", desc=True)
    return {
        **req,
        "contacts": contacts,
        "updates": updates,
        "compatibility_disclaimer": (
            "EmergencyRx Passport does NOT determine transfusion compatibility or authorize blood release. "
            "Confirm blood group and cross-matching with the receiving hospital and blood bank."
        ),
    }


def log_blood_bank_contact(
    request_id: int,
    payload: BloodBankContactLogRequest,
    current_user: Dict[str, Any],
    request: Any = None,
) -> Dict[str, Any]:
    req = db.query_one("blood_requests", {"id": request_id})
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blood request not found.")

    if payload.blood_bank_id is not None:
        bank = db.query_one("blood_banks", {"id": payload.blood_bank_id})
        if not bank:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blood bank not found.")

    sync_ts = get_synchronized_time()["timestamp"]
    db.insert_row(
        "blood_bank_contacts",
        {
            "blood_request_id": request_id,
            "blood_bank_id": payload.blood_bank_id,
            "external_place_id": (payload.external_place_id or "").strip(),
            "blood_bank_name": payload.blood_bank_name.strip(),
            "contact_number": (payload.contact_number or "").strip(),
            "distance_km": payload.distance_km,
            "contacted_by": current_user["full_name"],
            "contact_method": payload.contact_method,
            "response_summary": payload.response_summary.strip(),
            "confirmed_availability": payload.confirmed_availability,
            "confirmed_units": payload.confirmed_units,
            "contacted_at": sync_ts,
        },
    )

    prev_status = req["status"]
    new_status = prev_status
    if payload.confirmed_availability == "Confirmed" and prev_status in {"Pending", "Blood bank contacted"}:
        new_status = "Availability confirmed"
    elif prev_status == "Pending":
        new_status = "Blood bank contacted"

    if new_status != prev_status:
        db.update_rows("blood_requests", {"id": request_id}, {"status": new_status, "updated_at": sync_ts})
        db.insert_row(
            "blood_request_updates",
            {
                "blood_request_id": request_id,
                "previous_status": prev_status,
                "new_status": new_status,
                "update_note": f"Contacted {payload.blood_bank_name}: {payload.response_summary.strip()} ({payload.confirmed_availability})",
                "updated_by_user_id": current_user["id"],
                "updated_by_name": current_user["full_name"],
                "created_at": sync_ts,
            },
        )

    record_audit_log(
        action="BLOOD_BANK_CONTACTED",
        resource_type="blood_request",
        user=current_user,
        resource_id=req["request_uid"],
        details=f"Contacted '{payload.blood_bank_name}' -> {payload.confirmed_availability}",
        request=request,
    )
    return get_blood_request_detail(request_id)


def update_blood_request_status(
    request_id: int,
    payload: BloodRequestStatusUpdate,
    current_user: Dict[str, Any],
    request: Any = None,
) -> Dict[str, Any]:
    req = db.query_one("blood_requests", {"id": request_id})
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blood request not found.")

    sync_ts = get_synchronized_time()["timestamp"]
    prev_status = req["status"]
    db.update_rows(
        "blood_requests",
        {"id": request_id},
        {"status": payload.new_status, "updated_at": sync_ts},
    )
    db.insert_row(
        "blood_request_updates",
        {
            "blood_request_id": request_id,
            "previous_status": prev_status,
            "new_status": payload.new_status,
            "update_note": (payload.update_note or "").strip() or f"Status changed from {prev_status} to {payload.new_status}.",
            "updated_by_user_id": current_user["id"],
            "updated_by_name": current_user["full_name"],
            "created_at": sync_ts,
        },
    )
    record_audit_log(
        action="BLOOD_REQUEST_STATUS_UPDATED",
        resource_type="blood_request",
        user=current_user,
        resource_id=req["request_uid"],
        details=f"{prev_status} -> {payload.new_status}",
        request=request,
    )
    return get_blood_request_detail(request_id)
