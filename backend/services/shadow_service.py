"""Geometric building-shadow analysis for a point (flat terrain, extruded footprints).

For every time step the sun direction comes from services.sun_position (NOAA). A ray is cast from the
analysis point towards the sun in a local metric projection; a building blocks the sun when the ray
enters its real footprint polygon (Shapely) while the ray is still below the building top:

    ray height at distance d  = z0 + d * tan(elevation)
    blocked                   <=> z0 + d_entry * tan(elevation) < building height

Equivalently, a building of height H casts a shadow of length (H - z0) / tan(elevation) in the
direction azimuth + 180°. Night (sun below the horizon) is reported as night, never as building shade.
Not modelled: trees, terrain slope, real roof shapes, balconies, buildings outside the radius.
"""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any

from shapely import STRtree
from shapely.geometry import LineString, Point, shape  # noqa: F401

from services.buildings_service import LocalProjection
from services.sun_position import sun_position

STEP_MINUTES_DEFAULT = 15
SUNRISE_GEOMETRIC_ELEVATION_DEG = -0.833  # standard: upper limb at the horizon incl. refraction
TZ_NAME = "Europe/Istanbul"


def local_timezone() -> tzinfo:
    """Europe/Istanbul. Falls back to fixed UTC+3 (Turkey has used permanent UTC+3 since 2016-09-07)
    when the IANA database is not installed (e.g. Windows without the tzdata package)."""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(TZ_NAME)
    except Exception:  # noqa: BLE001 - ZoneInfoNotFoundError or missing module
        return timezone(timedelta(hours=3), TZ_NAME)


def iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def iso_local(moment: datetime, tz: tzinfo) -> str:
    return moment.astimezone(tz).replace(microsecond=0).isoformat()


# ------------------------------------------------------------------------ obstacles


def height_used(record: dict[str, Any]) -> tuple[float | None, str]:
    """height_m if present, else estimated_height_m; keeps where the value came from."""
    h = record["height"]
    if h.get("height_m") is not None:
        return float(h["height_m"]), h["height_source"]
    if h.get("estimated_height_m") is not None:
        return float(h["estimated_height_m"]), h["height_source"]
    return None, "unknown"


def reliability(source: str) -> str:
    return {
        "osm_height_tag": "recorded",
        "osm_building_parts": "recorded",
        "estimated_from_levels": "from_recorded_levels",
        "estimated_from_nearby_levels": "estimated_from_neighbours",
        "assumed_default_levels": "scenario_assumption",
    }.get(source, "unknown")


def build_obstacles(records: list[dict[str, Any]], latitude: float, longitude: float,
                    exclude: tuple[str, int] | None) -> tuple[list[dict[str, Any]], int]:
    """Footprints in metres around the analysis point (origin) with the height used."""
    proj = LocalProjection(latitude, longitude)
    obstacles, skipped = [], 0
    for r in records:
        if exclude and (r["osm_type"], r["osm_id"]) == exclude:
            continue
        h, source = height_used(r)
        if h is None or r.get("geometry") is None:
            skipped += 1
            continue
        obstacles.append({
            "osm_type": r["osm_type"], "osm_id": r["osm_id"], "height_m": h, "height_source": source,
            "height_reliability": reliability(source), "is_estimated": r["height"]["is_estimated"],
            "min_height_m": r.get("min_height_m") or 0.0,
            "geom": proj.project(shape(r["geometry"])),
        })
    return obstacles, skipped


class ShadowModel:
    def __init__(self, obstacles: list[dict[str, Any]], z0: float, radius_m: float):
        self.obstacles = obstacles
        self.z0 = z0
        self.radius_m = radius_m
        self.tree = STRtree([o["geom"] for o in obstacles]) if obstacles else None
        self.max_height = max((o["height_m"] for o in obstacles), default=0.0)

    def evaluate(self, elevation_deg: float, azimuth_deg: float) -> dict[str, Any]:
        if elevation_deg <= 0:
            return {"is_day": False, "is_shaded": None, "blocking": [], "ray_exceeds_radius": False}
        tan_el = math.tan(math.radians(elevation_deg))
        rise = self.max_height - self.z0
        reach = rise / tan_el if rise > 0 else 0.0  # farthest distance at which any building could block
        length = min(reach, self.radius_m)
        blocking = []
        if self.tree is not None and length > 0:
            az = math.radians(azimuth_deg)
            ray = LineString([(0.0, 0.0), (length * math.sin(az), length * math.cos(az))])
            origin = Point(0.0, 0.0)
            for idx in self.tree.query(ray):
                o = self.obstacles[int(idx)]
                hit = ray.intersection(o["geom"])
                if hit.is_empty:
                    continue
                d_entry = origin.distance(hit)
                d_exit = max(math.hypot(x, y) for x, y in _coords(hit))
                z_entry, z_exit = self.z0 + d_entry * tan_el, self.z0 + d_exit * tan_el
                # the ray occupies [z_entry, z_exit] inside the footprint; the building [min_height, height]
                if z_entry < o["height_m"] and z_exit > o["min_height_m"]:
                    blocking.append({**{k: o[k] for k in ("osm_type", "osm_id", "height_m", "height_source",
                                                          "height_reliability", "is_estimated")},
                                     "distance_m": round(d_entry, 1),
                                     "shadow_length_m": round(max(0.0, o["height_m"] - self.z0) / tan_el, 1)})
        blocking.sort(key=lambda b: b["distance_m"])
        return {"is_day": True, "is_shaded": bool(blocking), "blocking": blocking,
                "ray_exceeds_radius": reach > self.radius_m}

def _coords(geom):
    if hasattr(geom, "geoms"):
        for g in geom.geoms:
            yield from _coords(g)
    else:
        yield from geom.coords


# ---------------------------------------------------------------------- time series


def _crossing(lat: float, lon: float, t0: datetime, t1: datetime, rising: bool) -> datetime:
    """Bisection on geometric elevation = -0.833° between t0 and t1 (precision ~1 s)."""
    for _ in range(20):
        mid = t0 + (t1 - t0) / 2
        above = sun_position(lat, lon, mid)["geometric_elevation_deg"] > SUNRISE_GEOMETRIC_ELEVATION_DEG
        if above == rising:
            t1 = mid
        else:
            t0 = mid
    return t0 + (t1 - t0) / 2


def sunrise_sunset(lat: float, lon: float, day: date, tz: tzinfo) -> tuple[datetime | None, datetime | None]:
    start = datetime.combine(day, time(0, 0), tz)
    prev_t, prev_up = start, None
    sunrise = sunset = None
    for minutes in range(0, 24 * 60 + 1, 10):
        t = start + timedelta(minutes=minutes)
        up = sun_position(lat, lon, t)["geometric_elevation_deg"] > SUNRISE_GEOMETRIC_ELEVATION_DEG
        if prev_up is not None and up != prev_up:
            crossing = _crossing(lat, lon, prev_t, t, rising=up)
            if up and sunrise is None:
                sunrise = crossing
            elif not up:
                sunset = crossing
        prev_t, prev_up = t, up
    return sunrise, sunset


def instant(model: ShadowModel, lat: float, lon: float, moment: datetime, tz: tzinfo) -> dict[str, Any]:
    pos = sun_position(lat, lon, moment)
    result = model.evaluate(pos["elevation_deg"], pos["azimuth_deg"])
    return {
        "time_utc": iso_utc(moment),
        "time_local": iso_local(moment, tz),
        "sun_elevation_deg": pos["elevation_deg"],
        "sun_azimuth_deg": pos["azimuth_deg"],
        "shadow_direction_deg": round((pos["azimuth_deg"] + 180) % 360, 2) if result["is_day"] else None,
        **result,
    }


def daily(model: ShadowModel, lat: float, lon: float, day: date, tz: tzinfo,
          step_minutes: int = STEP_MINUTES_DEFAULT) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    start = datetime.combine(day, time(0, 0), tz)
    steps = int(24 * 60 / step_minutes)
    timeline = []
    for i in range(steps):
        moment = start + timedelta(minutes=i * step_minutes)
        pos = sun_position(lat, lon, moment)
        res = model.evaluate(pos["elevation_deg"], pos["azimuth_deg"])
        timeline.append({
            "time_local": iso_local(moment, tz), "time_utc": iso_utc(moment),
            "sun_elevation_deg": pos["elevation_deg"], "sun_azimuth_deg": pos["azimuth_deg"],
            "is_day": res["is_day"], "is_shaded": res["is_shaded"],
            "state": "night" if not res["is_day"] else ("shade" if res["is_shaded"] else "sun"),
            "blocking_osm_ids": [b["osm_id"] for b in res["blocking"]],
            "ray_exceeds_radius": res["ray_exceeds_radius"],
            "_blocking": res["blocking"],
        })

    hours = step_minutes / 60
    day_steps = [t for t in timeline if t["is_day"]]
    sun_steps = [t for t in day_steps if not t["is_shaded"]]
    shade_steps = [t for t in day_steps if t["is_shaded"]]

    # contiguous intervals
    intervals = []
    for t in timeline:
        if intervals and intervals[-1]["state"] == t["state"]:
            intervals[-1]["end_local"] = t["time_local"]
            intervals[-1]["_steps"] += 1
        else:
            intervals.append({"state": t["state"], "start_local": t["time_local"], "end_local": t["time_local"],
                              "start_utc": t["time_utc"], "_steps": 1})
    for iv in intervals:
        end = datetime.fromisoformat(iv["end_local"]) + timedelta(minutes=step_minutes)
        iv["end_local"] = iso_local(end, tz)
        iv["end_utc"] = iso_utc(end)
        iv["duration_h"] = round(iv.pop("_steps") * hours, 2)

    # which buildings cause how much shade
    by_building: dict[tuple, dict[str, Any]] = {}
    for t in shade_steps:
        for b in t["_blocking"]:
            key = (b["osm_type"], b["osm_id"])
            entry = by_building.setdefault(key, {k: b[k] for k in ("osm_type", "osm_id", "height_m", "height_source",
                                                                     "height_reliability", "is_estimated")}
                                           | {"shaded_h": 0.0})
            entry["shaded_h"] += hours
    shaded_by_estimate = sum(hours for t in shade_steps if all(b["is_estimated"] for b in t["_blocking"]))
    for t in timeline:
        t.pop("_blocking")

    sunrise, sunset = sunrise_sunset(lat, lon, day, tz)
    daylight_h = (sunset - sunrise).total_seconds() / 3600 if sunrise and sunset else None
    sampled_day_h = len(day_steps) * hours
    summary = {
        "date_local": day.isoformat(),
        "timezone": TZ_NAME,
        "step_minutes": step_minutes,
        "sunrise_local": iso_local(sunrise, tz) if sunrise else None,
        "sunset_local": iso_local(sunset, tz) if sunset else None,
        "sunrise_utc": iso_utc(sunrise) if sunrise else None,
        "sunset_utc": iso_utc(sunset) if sunset else None,
        "astronomical_daylight_h": round(daylight_h, 2) if daylight_h is not None else None,
        "sampled_daylight_h": round(sampled_day_h, 2),
        "sun_access_h": round(len(sun_steps) * hours, 2),
        "building_shade_h": round(len(shade_steps) * hours, 2),
        "shade_ratio": round(len(shade_steps) / len(day_steps), 3) if day_steps else None,
        "shade_h_only_estimated_heights": round(shaded_by_estimate, 2),
        "steps_ray_exceeds_radius": sum(t["ray_exceeds_radius"] for t in day_steps),
        "intervals": intervals,
        "shading_buildings": sorted(
            ({**v, "shaded_h": round(v["shaded_h"], 2)} for v in by_building.values()),
            key=lambda v: -v["shaded_h"]),
    }
    return summary, timeline

