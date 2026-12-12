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


def load_settings() -> Settings:
    return Settings(
        cors_origins=_parse_list(os.getenv("ECOTWIN_CORS_ORIGINS"), DEFAULT_CORS_ORIGINS),
        http_timeout_s=_parse_float(os.getenv("ECOTWIN_HTTP_TIMEOUT_S"), 10.0),
        open_meteo_base_url=os.getenv(
            "OPEN_METEO_BASE_URL", "https://api.open-meteo.com/v1/forecast"
        ),
    )


settings = load_settings()
