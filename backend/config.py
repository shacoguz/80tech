"""Backend configuration read from environment variables.

No secrets are stored in source code. All values have safe local defaults.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent

DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)
# Public Overpass instances, tried in order (one attempt each). overpass-api.de is the main
# instance; see https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances
# Scenario assumptions (levels) for buildings without OSM height/levels and without enough
# neighbours with known levels. Override: BUILDINGS_DEFAULT_LEVELS="apartment=5,house=2,..."
DEFAULT_BUILDING_LEVELS = {
    "urban_unknown": 5,        # type unknown (building=yes) in a city-centre context
    "apartment": 5,
    "suburban_residential": 3,  # residential / unknown type outside the centre
    "house": 2,                 # detached house
    "rural_residential": 2,     # residential / unknown type in a rural context
    "school": 3,
    "commercial": 3,
    "garage": 1,
    "general": 3,               # context undetermined or other building types
}
DEFAULT_OVERPASS_URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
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


def _parse_levels_map(raw: str | None) -> dict[str, float]:
    """'apartment=6,house=2' -> defaults updated with valid entries (unknown keys / bad values ignored)."""
    levels = dict(DEFAULT_BUILDING_LEVELS)
    for item in (raw or "").split(","):
        key, _, value = item.partition("=")
        key = key.strip()
        try:
            number = float(value)
        except ValueError:
            continue
        if key in levels and 0 < number <= 100:
            levels[key] = number
    return levels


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
    # Buildings (GET /api/buildings) - OpenStreetMap via Overpass API
    overpass_urls: list[str] = field(default_factory=lambda: list(DEFAULT_OVERPASS_URLS))
    overpass_user_agent: str = "EcoTwinAI-Backend/0.1 (environmental decision-support hackathon prototype)"
    overpass_timeout_s: float = 40.0  # per server attempt (HTTP, includes queueing); query [timeout:] is 25 s
    overpass_total_budget_s: float = 55.0  # all fallback attempts together
    buildings_cache_ttl_s: float = 24 * 3600
    # Persistent on-disk copy of Overpass area results (survives restarts; "" disables)
    buildings_disk_cache_dir: str = str(BACKEND_DIR / ".cache" / "overpass")
    buildings_disk_cache_ttl_s: float = 30 * 24 * 3600
    buildings_floor_height_m: float = 3.0  # assumption for height-from-levels estimates
    buildings_default_levels: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_BUILDING_LEVELS))
    buildings_default_radius_m: float = 150.0
    buildings_max_radius_m: float = 500.0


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
        overpass_urls=_parse_list(os.getenv("OVERPASS_URLS"), DEFAULT_OVERPASS_URLS),
        overpass_user_agent=(os.getenv("OVERPASS_USER_AGENT") or "").strip()
        or "EcoTwinAI-Backend/0.1 (environmental decision-support hackathon prototype)",
        overpass_timeout_s=_parse_float(os.getenv("OVERPASS_TIMEOUT_S"), 40.0),
        overpass_total_budget_s=_parse_float(os.getenv("OVERPASS_TOTAL_BUDGET_S"), 55.0),
        buildings_cache_ttl_s=_parse_float(os.getenv("BUILDINGS_CACHE_TTL_S"), 24 * 3600),
        buildings_default_levels=_parse_levels_map(os.getenv("BUILDINGS_DEFAULT_LEVELS")),
        buildings_disk_cache_dir=os.getenv("BUILDINGS_DISK_CACHE_DIR",
                                           str(BACKEND_DIR / ".cache" / "overpass")).strip(),
        buildings_disk_cache_ttl_s=_parse_float(os.getenv("BUILDINGS_DISK_CACHE_TTL_S"), 30 * 24 * 3600),
        buildings_floor_height_m=min(6.0, max(2.0, _parse_float(os.getenv("BUILDINGS_FLOOR_HEIGHT_M"), 3.0))),
        open_meteo_elevation_url=os.getenv(
            "OPEN_METEO_ELEVATION_URL", "https://api.open-meteo.com/v1/elevation"
        ),
    )


settings = load_settings()


def get_settings() -> Settings:
    """FastAPI dependency (overridable in tests)."""
    return settings
