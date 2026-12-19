"""
Extensible Live Blood Inventory Provider Layer (e.g. India e-RaktKosh / Hospital BBMS).

IMPORTANT COMPLIANCE & SAFETY BOUNDARIES:
- Never fabricates blood stock counts or pretends unverified stock is confirmed.
- Does NOT scrape restricted portals or bypass institutional authentication.
- India's e-RaktKosh (MoH&FW / C-DAC) requires official blood-centre registration
  (CDSCO/State Blood Cell license, State NHM Nodal Officer approval, and C-DAC
  eraktkosh@cdac.in onboarding credentials).
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
import httpx
from backend.config import settings


class BaseBloodInventoryProvider(ABC):
    """Contract for authorized external blood stock / BBMS integrations."""

    @abstractmethod
    def get_integration_status(self) -> Dict[str, Any]:
        """Return connectivity, configuration, and verification metadata."""

    @abstractmethod
    def fetch_bank_stock(self, bank_identifier: str) -> Dict[str, Any]:
        """Query live verified stock for an authorized blood center identifier."""


class ERaktKoshIntegrationAdapter(BaseBloodInventoryProvider):
    """
    Authorized e-RaktKosh / Institutional BBMS Integration Adapter.
    Active only when ERAKTKOSH_API_URL and ERAKTKOSH_API_KEY are configured on the server.
    """

    def get_integration_status(self) -> Dict[str, Any]:
        configured = bool(settings.ERAKTKOSH_API_URL and settings.ERAKTKOSH_API_KEY)
        return {
            "provider_name": "e-RaktKosh / Authorized BBMS Sync",
            "configured": configured,
            "mode": "CONNECTED_API" if configured else "UNCONFIGURED_STANDBY",
            "live_stock_verified": False if not configured else True,
            "onboarding_note": (
                "Connected to authorized institutional blood-inventory endpoint."
                if configured
                else (
                    "Availability not verified automatically: e-RaktKosh live stock sync requires "
                    "authorized institutional credentials from C-DAC / State NHM Nodal Officer "
                    "(eraktkosh@cdac.in) and a licensed blood centre code. Call blood bank directly "
                    "to confirm component stock."
                )
            ),
        }

    def fetch_bank_stock(self, bank_identifier: str) -> Dict[str, Any]:
        if not settings.ERAKTKOSH_API_URL or not settings.ERAKTKOSH_API_KEY:
            return {
                "bank_identifier": bank_identifier,
                "stock_confirmed": False,
                "availability_status": "Availability not verified",
                "data_source": "None (Authorized Inventory API Not Configured)",
                "components": [],
                "inventory": [],
            }
        try:
            res = httpx.get(
                f"{settings.ERAKTKOSH_API_URL.rstrip('/')}/stock",
                params={"facility_id": bank_identifier},
                headers={"Authorization": f"Bearer {settings.ERAKTKOSH_API_KEY}"},
                timeout=8.0,
            )
            res.raise_for_status()
            payload = res.json()
            return {
                "bank_identifier": bank_identifier,
                "stock_confirmed": True,
                "availability_status": "Live Verified via Authorized API",
                "data_source": "e-RaktKosh Authorized API",
                "components": payload.get("components", []),
                "inventory": payload.get("inventory", []),
                "last_updated_at": payload.get("last_updated_at"),
            }
        except Exception as exc:
            return {
                "bank_identifier": bank_identifier,
                "stock_confirmed": False,
                "availability_status": "Availability not verified",
                "data_source": f"Authorized API unreachable ({exc})",
                "components": [],
                "inventory": [],
            }


blood_inventory_provider = ERaktKoshIntegrationAdapter()
