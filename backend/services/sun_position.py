"""Astronomical sun position (NOAA Solar Calculator equations, no external dependency).

Reference: NOAA Global Monitoring Laboratory solar calculation spreadsheet
(https://gml.noaa.gov/grad/solcalc/calcdetails.html), based on Meeus, "Astronomical Algorithms".
Accuracy about ±0.01° for years 1800-2100 (excluding refraction modelling uncertainty near
the horizon). This is pure geometry: it ignores clouds, terrain and buildings.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone


def _julian_day(moment: datetime) -> float:
    moment = moment.astimezone(timezone.utc)
    return moment.timestamp() / 86400.0 + 2440587.5


def _refraction_deg(elevation: float) -> float:
    """Approximate atmospheric refraction (NOAA), degrees."""
    if elevation > 85.0:
        return 0.0
    te = math.tan(math.radians(elevation))
    if elevation > 5.0:
        arcsec = 58.1 / te - 0.07 / te**3 + 0.000086 / te**5
    elif elevation > -0.575:
        arcsec = 1735.0 + elevation * (-518.2 + elevation * (103.4 + elevation * (-12.79 + elevation * 0.711)))
    else:
        arcsec = -20.772 / te
    return arcsec / 3600.0


def sun_position(latitude: float, longitude: float, moment: datetime) -> dict[str, float]:
    """Return geometric and apparent (refraction-corrected) elevation and azimuth (0° = north, clockwise)."""
    jc = (_julian_day(moment) - 2451545.0) / 36525.0
    mean_long = (280.46646 + jc * (36000.76983 + jc * 0.0003032)) % 360.0
    mean_anom = 357.52911 + jc * (35999.05029 - 0.0001537 * jc)
    ecc = 0.016708634 - jc * (0.000042037 + 0.0000001267 * jc)
    m = math.radians(mean_anom)
    eq_ctr = (math.sin(m) * (1.914602 - jc * (0.004817 + 0.000014 * jc))
              + math.sin(2 * m) * (0.019993 - 0.000101 * jc) + math.sin(3 * m) * 0.000289)
    omega = math.radians(125.04 - 1934.136 * jc)
    app_long = mean_long + eq_ctr - 0.00569 - 0.00478 * math.sin(omega)
    mean_obliq = 23.0 + (26.0 + (21.448 - jc * (46.815 + jc * (0.00059 - jc * 0.001813))) / 60.0) / 60.0
    obliq = math.radians(mean_obliq + 0.00256 * math.cos(omega))
    declination = math.asin(math.sin(obliq) * math.sin(math.radians(app_long)))

    var_y = math.tan(obliq / 2) ** 2
    l0 = math.radians(mean_long)
    eq_time = 4 * math.degrees(
        var_y * math.sin(2 * l0) - 2 * ecc * math.sin(m) + 4 * ecc * var_y * math.sin(m) * math.cos(2 * l0)
        - 0.5 * var_y**2 * math.sin(4 * l0) - 1.25 * ecc**2 * math.sin(2 * m)
    )  # minutes

    utc = moment.astimezone(timezone.utc)
    minutes = utc.hour * 60 + utc.minute + utc.second / 60 + utc.microsecond / 6e7
    true_solar = (minutes + eq_time + 4 * longitude) % 1440
    hour_angle = true_solar / 4 - 180 if true_solar / 4 >= 0 else true_solar / 4 + 180

    lat = math.radians(latitude)
    cos_zenith = (math.sin(lat) * math.sin(declination)
                  + math.cos(lat) * math.cos(declination) * math.cos(math.radians(hour_angle)))
    zenith = math.acos(max(-1.0, min(1.0, cos_zenith)))
    elevation = 90.0 - math.degrees(zenith)

    denominator = math.cos(lat) * math.sin(zenith)
    if abs(denominator) < 1e-12:
        azimuth = 180.0 if latitude > 0 else 0.0
    else:
        cos_az = (math.sin(lat) * math.cos(zenith) - math.sin(declination)) / denominator
        az = math.degrees(math.acos(max(-1.0, min(1.0, cos_az))))
        azimuth = (az + 180.0) % 360.0 if hour_angle > 0 else (540.0 - az) % 360.0

    apparent = elevation + _refraction_deg(elevation)
    return {
        "elevation_deg": round(apparent, 2),
        "geometric_elevation_deg": round(elevation, 2),
        "azimuth_deg": round(azimuth, 2),
        "declination_deg": round(math.degrees(declination), 3),
        "equation_of_time_min": round(eq_time, 2),
    }
