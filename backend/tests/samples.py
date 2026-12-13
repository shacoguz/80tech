"""Upstream payload samples (shapes copied from real responses on 2026-12-12)."""

AQ_HOST = "air-quality-api.open-meteo.com"
OPENAQ_HOST = "api.openaq.org"

SAMPLE_OPEN_METEO_AQ = {
    "latitude": 41.2,
    "longitude": 32.600002,
    "utc_offset_seconds": 10800,
    "timezone": "Europe/Istanbul",
    "elevation": 315.0,
    "current_units": {
        "time": "iso8601", "interval": "seconds", "european_aqi": "EAQI",
        "pm2_5": "μg/m³", "pm10": "μg/m³", "nitrogen_dioxide": "μg/m³",
        "carbon_monoxide": "μg/m³", "sulphur_dioxide": "μg/m³",
        "ozone": "μg/m³", "dust": "μg/m³",
    },
    "current": {
        "time": "2026-12-12T18:00", "interval": 3600, "european_aqi": 53, "pm2_5": 38.4,
        "pm10": 44.9, "nitrogen_dioxide": 7.8, "carbon_monoxide": 377.0,
        "sulphur_dioxide": 2.8, "ozone": 55.0, "dust": 0.0,
    },
}
