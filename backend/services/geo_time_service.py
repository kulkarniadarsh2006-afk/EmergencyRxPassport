"""
GPS Geocoding, Real Nearby Blood Bank Places Lookup, and Synchronized Time API Service.

Providers:
- Geocoding & Real Nearby Blood Banks: OpenStreetMap Nominatim (zero API key required),
  with optional server-side Google Maps Geocoding/Places fallback when GOOGLE_MAPS_API_KEY
  is configured in `.env` (keys are never exposed to frontend JavaScript).
- Authoritative Time API: timeapi.io zone endpoint for synchronized emergency timestamps,
  with graceful fallback to Python timezone-aware server UTC/local clock.
"""

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo
import httpx
from backend.config import settings

OSM_HEADERS = {
    "User-Agent": "EmergencyRxPassport/1.0 (Emergency Medical Identification Platform)"
}

IST_TZ = timezone(timedelta(hours=5, minutes=30), name="IST")


def _resolve_local_tz(zone: str) -> tuple[Any, str]:
    try:
        return ZoneInfo(zone), zone
    except Exception:
        if zone in {"Asia/Kolkata", "Asia/Calcutta", "IST"}:
            return IST_TZ, "Asia/Kolkata"
        local_dt = datetime.now().astimezone()
        return local_dt.tzinfo or timezone.utc, str(local_dt.tzname() or "Local")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two GPS coordinates."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def get_synchronized_time(tz_name: Optional[str] = None) -> Dict[str, Any]:
    """
    Retrieve authoritative network time from TimeAPI.io (with timezone support),
    falling back safely to the server/laptop's local timezone-aware live clock.
    """
    zone = (tz_name or settings.BLOOD_FINDER_TIMEZONE or "Asia/Kolkata").strip()
    tz_obj, resolved_zone = _resolve_local_tz(zone)

    try:
        resp = httpx.get(
            "https://timeapi.io/api/time/current/zone",
            params={"timeZone": zone},
            timeout=8.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            dt_str = str(data.get("dateTime") or "")
            # Ensure ISO string carries timezone offset for unambiguous parsing
            try:
                parsed = datetime.fromisoformat(dt_str[:26])
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=tz_obj)
                iso_aware = parsed.isoformat()
                epoch_ms = int(parsed.timestamp() * 1000)
                time_sec = parsed.strftime("%H:%M:%S")
            except Exception:
                now_fb = datetime.now(tz_obj)
                iso_aware = now_fb.isoformat()
                epoch_ms = int(now_fb.timestamp() * 1000)
                time_sec = now_fb.strftime("%H:%M:%S")
            return {
                "timestamp": iso_aware,
                "epoch_ms": epoch_ms,
                "date": data.get("date"),
                "time_24h": data.get("time"),
                "time_with_seconds": time_sec,
                "timezone": data.get("timeZone", resolved_zone),
                "day_of_week": data.get("dayOfWeek"),
                "source": "TimeAPI.io (Live Network Time)",
                "external_synced": True,
            }
    except Exception:
        pass

    now = datetime.now(tz_obj)
    return {
        "timestamp": now.isoformat(),
        "epoch_ms": int(now.timestamp() * 1000),
        "date": now.strftime("%m/%d/%Y"),
        "time_24h": now.strftime("%H:%M"),
        "time_with_seconds": now.strftime("%H:%M:%S"),
        "timezone": resolved_zone,
        "day_of_week": now.strftime("%A"),
        "source": "Laptop / Server Local Live Clock",
        "external_synced": False,
    }


def detect_network_location() -> Dict[str, Any]:
    """
    Fallback network geolocation (IP-based) when browser GPS permission is blocked or
    unavailable on a desktop/laptop without hardware GPS.
    """
    try:
        resp = httpx.get("https://ipwho.is/", timeout=6.0)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("success", True) and data.get("latitude") is not None:
                lat = float(data["latitude"])
                lon = float(data["longitude"])
                rev = reverse_geocode(lat, lon)
                city_label = ", ".join(
                    p for p in [data.get("city"), data.get("region"), data.get("country")] if p
                )
                return {
                    "latitude": lat,
                    "longitude": lon,
                    "display_name": rev.get("display_name") or city_label,
                    "city": data.get("city") or "",
                    "region": data.get("region") or "",
                    "provider": "Network IP Geolocation (ipwho.is)",
                    "accuracy_note": "Approximate network location (enable browser Location permission for street-level Wi-Fi/GPS accuracy).",
                }
    except Exception:
        pass

    raise LookupError("Unable to detect network location automatically. Please allow browser location or enter your address.")


def geocode_location(query: str) -> Dict[str, Any]:
    """Convert an address, landmark, or city string into real GPS coordinates."""
    q = (query or "").strip()
    if len(q) < 2:
        raise ValueError("Location query must be at least 2 characters.")

    if settings.GOOGLE_MAPS_API_KEY:
        try:
            g_resp = httpx.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={"address": q, "key": settings.GOOGLE_MAPS_API_KEY},
                timeout=8.0,
            )
            if g_resp.status_code == 200:
                g_data = g_resp.json()
                results = g_data.get("results") or []
                if results:
                    top = results[0]
                    loc = top["geometry"]["location"]
                    return {
                        "latitude": float(loc["lat"]),
                        "longitude": float(loc["lng"]),
                        "display_name": top.get("formatted_address", q),
                        "provider": "Google Geocoding API",
                        "candidates": [
                            {
                                "latitude": float(r["geometry"]["location"]["lat"]),
                                "longitude": float(r["geometry"]["location"]["lng"]),
                                "display_name": r.get("formatted_address", ""),
                            }
                            for r in results[:5]
                        ],
                    }
        except Exception:
            pass

    resp = httpx.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": q, "format": "jsonv2", "addressdetails": 1, "limit": 5},
        headers=OSM_HEADERS,
        timeout=10.0,
    )
    resp.raise_for_status()
    items = resp.json() or []
    if not items:
        raise LookupError(f"No matching real location found for '{q}'.")

    top = items[0]
    return {
        "latitude": float(top["lat"]),
        "longitude": float(top["lon"]),
        "display_name": top.get("display_name", q),
        "provider": "OpenStreetMap Nominatim Geocoder",
        "candidates": [
            {
                "latitude": float(it["lat"]),
                "longitude": float(it["lon"]),
                "display_name": it.get("display_name", ""),
            }
            for it in items
        ],
    }


def reverse_geocode(lat: float, lon: float) -> Dict[str, Any]:
    """Convert browser GPS coordinates (lat, lon) into a real street/city address."""
    if settings.GOOGLE_MAPS_API_KEY:
        try:
            g_resp = httpx.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={"latlng": f"{lat},{lon}", "key": settings.GOOGLE_MAPS_API_KEY},
                timeout=8.0,
            )
            if g_resp.status_code == 200:
                results = g_resp.json().get("results") or []
                if results:
                    return {
                        "latitude": lat,
                        "longitude": lon,
                        "display_name": results[0].get("formatted_address", f"{lat:.5f}, {lon:.5f}"),
                        "provider": "Google Reverse Geocoding API",
                    }
        except Exception:
            pass

    try:
        resp = httpx.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lon, "format": "jsonv2", "addressdetails": 1},
            headers=OSM_HEADERS,
            timeout=10.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            return {
                "latitude": lat,
                "longitude": lon,
                "display_name": data.get("display_name") or f"{lat:.5f}, {lon:.5f}",
                "address": data.get("address", {}),
                "provider": "OpenStreetMap Nominatim Reverse Geocoder",
            }
    except Exception:
        pass

    return {
        "latitude": lat,
        "longitude": lon,
        "display_name": f"GPS Coordinates ({lat:.5f}, {lon:.5f})",
        "provider": "Device GPS Coordinates",
    }


def _extract_osm_phone(extra: Dict[str, Any]) -> str:
    for key in ("contact:phone", "phone", "contact:mobile", "mobile", "emergency:phone"):
        val = str(extra.get(key) or "").strip()
        if val:
            return val
    return ""


def _is_valid_blood_facility(item: Dict[str, Any]) -> bool:
    cls = str(item.get("class") or "").lower()
    typ = str(item.get("type") or "").lower()
    name = str(item.get("name") or item.get("display_name") or "").lower()

    # Reject pure streets/bus stops/parks named "blood bank road"
    if cls in {"highway", "railway", "landuse", "boundary", "waterway"}:
        return False
    if typ in {"bus_stop", "residential", "tertiary", "secondary", "primary"}:
        return False

    return any(
        kw in name or kw in typ
        for kw in ["blood", "rakta", "rakt", "transfusion", "red cross", "plasma", "hospital"]
    )


def find_nearby_live_blood_banks(
    lat: float,
    lon: float,
    radius_km: float = 25.0,
    limit: int = 25,
) -> Dict[str, Any]:
    """
    Query real registered blood bank locations near (lat, lon).
    Uses Google Places Nearby Search if GOOGLE_MAPS_API_KEY is configured, otherwise
    OpenStreetMap Nominatim bounded place search. Never invents fake blood banks or stock.
    """
    results: List[Dict[str, Any]] = []
    seen_coords: List[tuple[str, float, float]] = []
    provider_used = "OpenStreetMap Nominatim Places"
    provider_warning = ""

    # Optional server-side Google Places Nearby Search
    if settings.GOOGLE_MAPS_API_KEY:
        try:
            g_resp = httpx.get(
                "https://maps.googleapis.com/maps/api/place/nearbysearch/json",
                params={
                    "location": f"{lat},{lon}",
                    "radius": int(min(max(radius_km, 1.0), 50.0) * 1000),
                    "keyword": "blood bank",
                    "key": settings.GOOGLE_MAPS_API_KEY,
                },
                timeout=10.0,
            )
            if g_resp.status_code == 200:
                g_items = g_resp.json().get("results") or []
                provider_used = "Google Places API"
                for p in g_items[:limit]:
                    gloc = p.get("geometry", {}).get("location", {})
                    plat, plon = float(gloc.get("lat", lat)), float(gloc.get("lng", lon))
                    dist = haversine_km(lat, lon, plat, plon)
                    if dist > radius_km:
                        continue
                    results.append(
                        {
                            "record_origin": "live_map_directory",
                            "blood_bank_id": None,
                            "external_place_id": f"GPLACE:{p.get('place_id')}",
                            "bank_uid": None,
                            "name": p.get("name", "Blood Bank"),
                            "address": p.get("vicinity") or "Address available on directions map",
                            "latitude": plat,
                            "longitude": plon,
                            "distance_km": dist,
                            "contact_number": "",
                            "operating_hours": (
                                "Open Now"
                                if (p.get("opening_hours") or {}).get("open_now") is True
                                else "Call to confirm hours"
                            ),
                            "available_components": [],
                            "blood_group_stock": [],
                            "stock_confirmed": False,
                            "availability_status": "Availability not verified",
                            "last_stock_update": None,
                            "verification_status": "Map Directory Listing",
                            "data_source": "Google Places API",
                        }
                    )
                if results:
                    results.sort(key=lambda r: r["distance_km"])
                    return {
                        "provider": provider_used,
                        "warning": provider_warning,
                        "blood_banks": results[:limit],
                    }
        except Exception as exc:
            provider_warning = f"Google Places lookup failed ({exc}); fell back to OpenStreetMap."

    # OpenStreetMap Nominatim bounded search (free, accurate real POIs worldwide & across India)
    # 1 deg lat ~ 111 km; compute bounding box covering radius_km
    lat_delta = max(0.05, min(radius_km / 111.0, 1.5))
    lon_delta = max(0.05, min(radius_km / (111.0 * max(math.cos(math.radians(lat)), 0.2)), 1.5))
    viewbox = f"{lon - lon_delta},{lat + lat_delta},{lon + lon_delta},{lat - lat_delta}"

    queries = ["blood bank", "blood centre"]
    for q_term in queries:
        try:
            resp = httpx.get(
                "https://nominatim.openstreetmap.org/search",
                params={
                    "q": q_term,
                    "format": "jsonv2",
                    "addressdetails": 1,
                    "extratags": 1,
                    "namedetails": 1,
                    "viewbox": viewbox,
                    "bounded": 1,
                    "limit": 25,
                },
                headers=OSM_HEADERS,
                timeout=10.0,
            )
            if resp.status_code != 200:
                provider_warning = f"Map directory returned HTTP {resp.status_code}."
                continue
            for item in resp.json() or []:
                if not _is_valid_blood_facility(item):
                    continue
                plat = float(item["lat"])
                plon = float(item["lon"])
                dist = haversine_km(lat, lon, plat, plon)
                if dist > radius_km:
                    continue

                raw_name = (
                    (item.get("namedetails") or {}).get("name")
                    or item.get("name")
                    or str(item.get("display_name", "")).split(",")[0].strip()
                )
                norm_name = raw_name.lower().strip()
                # Deduplicate near-identical listings within 100m
                is_dup = any(
                    (n == norm_name or haversine_km(plat, plon, slat, slon) < 0.08)
                    for n, slat, slon in seen_coords
                )
                if is_dup:
                    continue
                seen_coords.append((norm_name, plat, plon))

                extra = item.get("extratags") or {}
                phone = _extract_osm_phone(extra)
                hours = str(extra.get("opening_hours") or "").strip() or "Call blood bank to confirm hours"
                op_type = str(extra.get("operator:type") or "").strip()

                results.append(
                    {
                        "record_origin": "live_map_directory",
                        "blood_bank_id": None,
                        "external_place_id": f"OSM:{item.get('osm_type', 'node')}:{item.get('osm_id')}",
                        "bank_uid": None,
                        "name": raw_name,
                        "address": item.get("display_name", ""),
                        "latitude": plat,
                        "longitude": plon,
                        "distance_km": dist,
                        "contact_number": phone,
                        "alternate_contact": str(extra.get("contact:mobile") or "").strip(),
                        "website": str(extra.get("website") or "").strip(),
                        "operator_type": op_type or "Registered Map Facility",
                        "operating_hours": hours,
                        "available_components": [],
                        "blood_group_stock": [],
                        "stock_confirmed": False,
                        "availability_status": "Availability not verified",
                        "last_stock_update": None,
                        "verification_status": "Map Directory Listing (Stock Unverified)",
                        "data_source": "OpenStreetMap Nominatim Directory",
                    }
                )
        except Exception as exc:
            provider_warning = f"Live map lookup unavailable ({exc}). Showing locally registered blood banks."

    results.sort(key=lambda r: r["distance_km"])
    return {
        "provider": provider_used,
        "warning": provider_warning,
        "blood_banks": results[:limit],
    }
