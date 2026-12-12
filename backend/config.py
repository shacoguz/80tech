"""Backend configuration read from environment variables.

No secrets are stored in source code. All values have safe local defaults.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)


def _parse_list(raw: str | None, default: tuple[str, ...]) -> list[str]:
    if raw is None or not raw.strip():
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def _parse_float(raw: str | None, default: float) -> float:
    try:
        value = float(raw) if raw is not None else default
    except ValueError:
        return default
    return value if value > 0 else default


@dataclass(frozen=True)
class Settings:
    app_version: str = "0.1.0"
    cors_origins: list[str] = field(default_factory=lambda: list(DEFAULT_CORS_ORIGINS))
    http_timeout_s: float = 10.0
    open_meteo_base_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_aq_base_url: str = "https://air-quality-api.open-meteo.com/v1/air-quality"
    # Model-based air quality source: pending team approval (sozlesmeson.md names OpenAQ).
    open_meteo_aq_enabled: bool = True
    openaq_base_url: str = "https://api.openaq.org/v3"
    openaq_api_key: str | None = None
    openaq_max_stations: int = 3
    openaq_stale_after_hours: float = 3.0
    nominatim_base_url: str = "https://nominatim.openstreetmap.org"
    # Nominatim policy: identify the application (stock library User-Agents are not allowed).
    nominatim_user_agent: str = "EcoTwinAI-Backend/0.1 (environmental decision-support hackathon prototype)"
    nominatim_email: str | None = None
    nominatim_min_interval_s: float = 1.1  # policy: absolute max 1 request/second per application
    nominatim_max_wait_s: float = 8.0
    open_meteo_elevation_url: str = "https://api.open-meteo.com/v1/elevation"
    pvgis_base_url: str = "https://re.jrc.ec.europa.eu/api/v5_3"
    pvgis_timeout_s: float = 20.0


def _parse_bool(raw: str | None, default: bool) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_settings() -> Settings:
    return Settings(
        cors_origins=_parse_list(os.getenv("ECOTWIN_CORS_ORIGINS"), DEFAULT_CORS_ORIGINS),
        http_timeout_s=_parse_float(os.getenv("ECOTWIN_HTTP_TIMEOUT_S"), 10.0),
        open_meteo_base_url=os.getenv(
            "OPEN_METEO_BASE_URL", "https://api.open-meteo.com/v1/forecast"
        ),
        open_meteo_aq_base_url=os.getenv(
            "OPEN_METEO_AQ_BASE_URL", "https://air-quality-api.open-meteo.com/v1/air-quality"
        ),
        open_meteo_aq_enabled=_parse_bool(os.getenv("ECOTWIN_ENABLE_OPEN_METEO_AQ"), True),
        openaq_base_url=os.getenv("OPENAQ_BASE_URL", "https://api.openaq.org/v3"),
        openaq_api_key=(os.getenv("OPENAQ_API_KEY") or "").strip() or None,
        openaq_stale_after_hours=_parse_float(os.getenv("OPENAQ_STALE_AFTER_HOURS"), 3.0),
        nominatim_base_url=os.getenv("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org"),
        nominatim_user_agent=(os.getenv("NOMINATIM_USER_AGENT") or "").strip()
        or "EcoTwinAI-Backend/0.1 (environmental decision-support hackathon prototype)",
        nominatim_email=(os.getenv("NOMINATIM_EMAIL") or "").strip() or None,
        nominatim_min_interval_s=max(1.0, _parse_float(os.getenv("NOMINATIM_MIN_INTERVAL_S"), 1.1)),
        pvgis_base_url=os.getenv("PVGIS_BASE_URL", "https://re.jrc.ec.europa.eu/api/v5_3"),
        pvgis_timeout_s=_parse_float(os.getenv("PVGIS_TIMEOUT_S"), 20.0),
        open_meteo_elevation_url=os.getenv(
            "OPEN_METEO_ELEVATION_URL", "https://api.open-meteo.com/v1/elevation"
        ),
    )


settings = load_settings()


def get_settings() -> Settings:
    """FastAPI dependency (overridable in tests)."""
    return settings
