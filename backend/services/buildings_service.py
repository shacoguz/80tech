"""Building footprints, heights and point selection from OSM elements (Shapely + PyProj).

Coordinates
- Overpass gives {lat, lon}; GeoJSON output is [lon, lat] (RFC 7946, exterior rings counter-clockwise).
- Metric work happens in a local azimuthal equidistant projection centred on the query point
  (distortion < 0.01 % within a few km). Area and perimeter use geodesic WGS84 formulas (pyproj.Geod).

Heights (priority, never invented)
1. OSM height=* (top of roof incl.; "recorded in OSM", not verified by us)
2. max recorded/estimated height of the building's building:part elements
3. building:levels x floor height (+ roof:height if recorded) - an ESTIMATE
4. otherwise null (unknown)
"""

from __future__ import annotations

import math
import re
from typing import Any

from pyproj import Geod, Transformer
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, mapping
from shapely.geometry.polygon import orient
import shapely
from shapely.ops import linemerge, polygonize, unary_union
from shapely.validation import explain_validity

GEOD = Geod(ellps="WGS84")
BOUNDARY_TOLERANCE_M = 1.0
MAX_PLAUSIBLE_HEIGHT_M = 1000.0
MAX_PLAUSIBLE_LEVELS = 200

# building=* values that are not standing, completed buildings
NON_ACTIVE_BUILDING_VALUES = {
    "construction": "under_construction",
    "proposed": "proposed",
    "demolished": "demolished",
    "destroyed": "destroyed",
    "razed": "demolished",
    "ruins": "ruins",
    "no": "not_a_building",
}
RELEVANT_TAGS = (
    "building", "building:part", "name", "building:levels", "building:levels:underground", "building:min_level",
    "height", "min_height", "roof:shape", "roof:height", "roof:angle", "roof:direction", "roof:orientation",
    "roof:levels", "construction", "ruins", "abandoned", "disused",
)
_COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
_COMPASS8 = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
_LEN_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(m|meter|meters|metre|metres|ft|feet)?\s*$", re.I)
_FT_IN_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)'\s*(?:(\d+(?:\.\d+)?)\")?\s*$")
FT = 0.3048


# ------------------------------------------------------------------------ tag parsing


def parse_length_m(raw: Any) -> float | None:
    """OSM length value -> metres. Supports '12', '12.5', '12 m', '40 ft', 7'4". Invalid -> None."""
    if raw is None:
        return None
    text = str(raw).strip()
    value: float | None = None
    match = _LEN_RE.match(text)
    if match:
        number = float(match.group(1).replace(",", "."))
        unit = (match.group(2) or "m").lower()
        value = number * FT if unit in ("ft", "feet") else number
    else:
        match = _FT_IN_RE.match(text)
        if match:
            value = float(match.group(1)) * FT + float(match.group(2) or 0) * 0.0254
    if value is None or not (0 < value <= MAX_PLAUSIBLE_HEIGHT_M):
        return None
    return round(value, 2)


def parse_levels(raw: Any, *, allow_zero: bool = False) -> float | None:
    if raw is None:
        return None
    try:
        value = float(str(raw).strip().replace(",", "."))
    except ValueError:
        return None
    if math.isnan(value) or value < 0 or (value == 0 and not allow_zero) or value > MAX_PLAUSIBLE_LEVELS:
        return None
    return int(value) if value.is_integer() else value


def parse_angle(raw: Any) -> float | None:
    if raw is None:
        return None
    try:
        value = float(str(raw).strip().rstrip("°"))
    except ValueError:
        return None
    return value if 0 <= value <= 90 else None


def parse_direction(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip().upper()
    if text in _COMPASS:
        return _COMPASS.index(text) * 22.5
    try:
        value = float(text)
    except ValueError:
        return None
    return value % 360 if 0 <= value <= 360 else None


def compass8(bearing: float | None) -> str | None:
    return None if bearing is None else _COMPASS8[int(((bearing % 360) + 22.5) // 45) % 8]


# ------------------------------------------------------------------------- geometry


class LocalProjection:
    """WGS84 <-> local azimuthal equidistant metres centred on the query point."""

    def __init__(self, latitude: float, longitude: float):
        crs = f"+proj=aeqd +lat_0={latitude} +lon_0={longitude} +datum=WGS84 +units=m +no_defs"
        self.to_m = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
        self.to_deg = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform

    def project(self, geom):
        return shapely.transform(geom, self.to_m, interleaved=False)

    def unproject(self, geom):
        return shapely.transform(geom, self.to_deg, interleaved=False)


def _ring_coords(points: list[dict[str, Any]] | None) -> list[tuple[float, float]] | None:
    """Overpass geometry [{lat, lon}] -> [(lon, lat)]; None if any node is missing."""
    if not points or any(p is None or "lat" not in p or "lon" not in p for p in points):
        return None
    return [(float(p["lon"]), float(p["lat"])) for p in points]


def way_polygon(element: dict[str, Any]) -> tuple[Polygon | None, str | None]:
    coords = _ring_coords(element.get("geometry"))
    if coords is None:
        return None, "missing_node_coordinates"
    if len(coords) < 4 or coords[0] != coords[-1]:
        return None, "unclosed_way"
    polygon = Polygon(coords)
    if not polygon.is_valid:
        reason = explain_validity(polygon).lower()
        if "self-intersection" in reason or "ring self" in reason:
            return None, "invalid_polygon_self_intersection"
        return None, "invalid_polygon"
    if polygon.is_empty or polygon.area == 0:
        return None, "zero_area"
    return polygon, None


def relation_polygon(element: dict[str, Any]) -> tuple[Polygon | MultiPolygon | None, str | None]:
    """Assemble a multipolygon relation (outer/inner ways, possibly split into segments). Holes kept."""
    members = element.get("members")
    if not isinstance(members, list):
        return None, "missing_members"
    lines: dict[str, list[LineString]] = {"outer": [], "inner": []}
    for member in members:
        if member.get("type") != "way":
            continue
        role = member.get("role") or "outer"
        if role not in lines:
            continue
        coords = _ring_coords(member.get("geometry"))
        if coords is None:
            return None, "missing_member_geometry"
        if len(coords) >= 2:
            lines[role].append(LineString(coords))
    if not lines["outer"]:
        return None, "no_outer_ring"

    def rings(parts: list[LineString]) -> list[Polygon]:
        return list(polygonize(linemerge(parts))) if parts else []

    outers, inners = rings(lines["outer"]), rings(lines["inner"])
    if not outers:
        return None, "outer_ring_not_closed"
    holes_union = unary_union(inners) if inners else None
    polygons = []
    for outer in outers:
        poly = outer.difference(holes_union) if holes_union is not None else outer
        if poly.is_empty:
            continue
        polygons.extend(poly.geoms if isinstance(poly, MultiPolygon) else [poly])
    if not polygons:
        return None, "empty_after_holes"
    geom = polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)
    if not geom.is_valid:
        return None, "invalid_multipolygon"
    return geom, None


def element_geometry(element: dict[str, Any]):
    if element.get("type") == "way":
        return way_polygon(element)
    if element.get("type") == "relation":
        return relation_polygon(element)
    return None, "unsupported_type"


def to_geojson(geom) -> dict[str, Any]:
    """GeoJSON Polygon/MultiPolygon, [lon, lat], exterior CCW / holes CW (RFC 7946), 7 decimals (~1 cm)."""
    if isinstance(geom, Polygon):
        geom = orient(geom, sign=1.0)
    else:
        geom = MultiPolygon([orient(p, sign=1.0) for p in geom.geoms])
    data = mapping(geom)

    def rnd(obj):
        if isinstance(obj, (list, tuple)):
            if obj and isinstance(obj[0], (int, float)):
                return [round(obj[0], 7), round(obj[1], 7)]
            return [rnd(o) for o in obj]
        return obj

    return {"type": data["type"], "coordinates": rnd(data["coordinates"])}


def geodesic_area_perimeter(geom) -> tuple[float, float]:
    area, perimeter = GEOD.geometry_area_perimeter(geom)  # geodesic on WGS84; holes subtracted
    return abs(area), perimeter


def long_axis_bearing(geom_m) -> float | None:
    """Bearing (0-180°, from north) of the long side of the minimum rotated rectangle. Geometry only."""
    rect = geom_m.minimum_rotated_rectangle
    if not isinstance(rect, Polygon):
        return None
    (x0, y0), (x1, y1), (x2, y2) = list(rect.exterior.coords)[:3]
    a, b = (x1 - x0, y1 - y0), (x2 - x1, y2 - y1)
    dx, dy = a if math.hypot(*a) >= math.hypot(*b) else b
    if math.hypot(dx, dy) == 0:
        return None
    return round(math.degrees(math.atan2(dx, dy)) % 180, 1)


# -------------------------------------------------------------------------- heights


def resolve_height(tags: dict[str, str], floor_height_m: float, floor_height_is_default: bool) -> dict[str, Any]:
    recorded = parse_length_m(tags.get("height"))
    levels = parse_levels(tags.get("building:levels"))
    roof_height = parse_length_m(tags.get("roof:height"))
    roof_levels = parse_levels(tags.get("roof:levels"), allow_zero=True)
    assumptions: list[str] = []
    notes: list[str] = []
    if tags.get("height") is not None and recorded is None:
        notes.append(f"height tag '{tags.get('height')}' could not be interpreted and was ignored")

    result: dict[str, Any] = {
        "height_m": None, "recorded_height_m": recorded, "estimated_height_m": None, "estimated_levels": None,
        "height_source": "unknown", "height_method": None, "is_estimated": False,
        "assumptions": assumptions, "notes": notes,
    }
    if recorded is not None:
        result.update(height_m=recorded, height_source="osm_height_tag",
                      height_method="OSM height=* (ground to top of roof, as recorded by OSM mappers)")
    elif levels is not None:
        estimate = levels * floor_height_m
        method = f"building:levels ({levels}) x {floor_height_m} m per level"
        assumptions.append(
            f"{floor_height_m} m per level ({'default assumption' if floor_height_is_default else 'user assumption'}); "
            "real storey height depends on building type"
        )
        if roof_height is not None:
            estimate += roof_height
            method += f" + roof:height ({roof_height} m)"
        elif roof_levels:
            assumptions.append("roof:levels present but roof:height missing: roof not added (facade height only)")
        result.update(height_m=round(estimate, 2), estimated_height_m=round(estimate, 2),
                      height_source="estimated_from_levels", height_method=method, is_estimated=True)
    return result


def resolve_min_height(tags: dict[str, str], floor_height_m: float) -> tuple[float | None, str | None]:
    min_height = parse_length_m(tags.get("min_height"))
    if min_height is not None:
        return min_height, "osm_min_height_tag"
    min_level = parse_levels(tags.get("building:min_level"))
    if min_level:
        return round(min_level * floor_height_m, 2), "estimated_from_building:min_level"
    return None, None


def roof_info(tags: dict[str, str]) -> dict[str, Any]:
    return {
        "shape": tags.get("roof:shape"),
        "height_m": parse_length_m(tags.get("roof:height")),
        "angle_deg": parse_angle(tags.get("roof:angle")),
        "direction_deg": parse_direction(tags.get("roof:direction")),
        "orientation": tags.get("roof:orientation") if tags.get("roof:orientation") in ("along", "across") else None,
        "levels": parse_levels(tags.get("roof:levels"), allow_zero=True),
        "source": "osm_tags",
    }


# ------------------------------------------------------------------------- analysis


def classify(element: dict[str, Any]) -> str:
    """'building', 'part', or a non-active reason."""
    tags = element.get("tags") or {}
    building = tags.get("building")
    if building is not None:
        if building in NON_ACTIVE_BUILDING_VALUES:
            return NON_ACTIVE_BUILDING_VALUES[building]
        return "building"
    part = tags.get("building:part")
    if part is not None and part != "no":
        return "part"
    return "not_a_building"


# ------------------------------------------------------------- height estimation (3 & 4)
# Used only when a building has neither OSM height nor building:levels (nor parts with heights).
# Results go to estimated_levels / estimated_height_m with is_estimated=True; height_m stays null.

NEIGHBOR_RADIUS_M = 300.0
NEIGHBOR_MIN_SAME_TYPE = 3   # same category within NEIGHBOR_RADIUS_M
NEIGHBOR_MIN_ANY_TYPE = 5    # any category within NEIGHBOR_RADIUS_M / 2
NEIGHBOR_MAX_USED = 15       # nearest k neighbours enter the median
URBAN_MIN_DENSITY_PER_HA = 3.0
URBAN_MIN_COVERAGE = 0.15
RURAL_MAX_DENSITY_PER_HA = 0.5
RURAL_MAX_COVERAGE = 0.03
MIN_CONTEXT_RADIUS_M = 100.0
CONTEXT_RADIUS_M = 150.0  # fixed, so the same point gets the same context whatever radius_m is

CATEGORY_BY_TYPE = {
    "apartments": "apartment",
    "residential": "residential", "dormitory": "residential",
    "house": "house", "detached": "house", "semidetached_house": "house", "bungalow": "house",
    "terrace": "house", "farm": "house", "cabin": "house",
    "school": "school", "university": "school", "college": "school", "kindergarten": "school",
    "commercial": "commercial", "retail": "commercial", "office": "commercial", "supermarket": "commercial",
    "garage": "garage", "garages": "garage", "carport": "garage", "shed": "garage",
    "yes": "unknown",
}


def building_category(building_type: str | None) -> str:
    return CATEGORY_BY_TYPE.get(building_type or "yes", "other")


def classify_density(density_per_ha: float, coverage: float) -> str:
    """Urban / suburban / rural thresholds shared by area_context and /api/land-use."""
    if density_per_ha >= URBAN_MIN_DENSITY_PER_HA or coverage >= URBAN_MIN_COVERAGE:
        return "urban"
    if density_per_ha < RURAL_MAX_DENSITY_PER_HA and coverage < RURAL_MAX_COVERAGE:
        return "rural"
    return "suburban"


def area_context(records: list[dict[str, Any]], radius_m: float) -> dict[str, Any]:
    """Urban / suburban / rural from recorded building density and coverage around the point.

    Uses only recorded OSM footprints (never estimates). Evaluated within CONTEXT_RADIUS_M (or the
    request radius if smaller).
    """
    radius_m = min(radius_m, CONTEXT_RADIUS_M)
    if radius_m < MIN_CONTEXT_RADIUS_M:
        return {"classification": "undetermined", "building_density_per_ha": None, "built_up_ratio": None,
                "radius_m": radius_m, "method": f"radius below {MIN_CONTEXT_RADIUS_M:g} m: density not reliable"}
    circle_m2 = math.pi * radius_m ** 2
    inside = [r for r in records if r["distance_to_boundary_m"] <= radius_m]
    density = len(inside) / (circle_m2 / 10_000)
    coverage = min(1.0, sum(r["footprint_area_m2"] for r in inside) / circle_m2)
    label = classify_density(density, coverage)
    return {
        "classification": label, "building_density_per_ha": round(density, 2), "built_up_ratio": round(coverage, 3),
        "radius_m": radius_m,
        "method": (f"OSM buildings within {radius_m:g} m: urban if >= {URBAN_MIN_DENSITY_PER_HA:g}/ha or "
                   f"coverage >= {URBAN_MIN_COVERAGE:.0%}; rural if < {RURAL_MAX_DENSITY_PER_HA:g}/ha and coverage "
                   f"< {RURAL_MAX_COVERAGE:.0%}; otherwise suburban. Missing OSM buildings bias towards rural."),
    }


def _element_centre(element: dict[str, Any]) -> tuple[float, float] | None:
    b = element.get("bounds")
    if isinstance(b, dict) and all(k in b for k in ("minlat", "maxlat", "minlon", "maxlon")):
        return (b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2
    pts = [p for p in (element.get("geometry") or []) if isinstance(p, dict) and "lat" in p]
    if not pts:
        return None
    return sum(p["lat"] for p in pts) / len(pts), sum(p["lon"] for p in pts) / len(pts)


def levels_pool(elements: list[dict[str, Any]]) -> list[tuple[float, float, float, str, tuple]]:
    """Active building outlines with recorded building:levels: (lat, lon, levels, category, key)."""
    pool = []
    for element in elements:
        if element.get("type") not in ("way", "relation") or classify(element) != "building":
            continue
        tags = element.get("tags") or {}
        levels = parse_levels(tags.get("building:levels"))
        centre = _element_centre(element) if levels is not None else None
        if centre is not None:
            pool.append((centre[0], centre[1], levels, building_category(tags.get("building")),
                         (element["type"], element["id"])))
    return pool


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def estimate_levels(lat: float, lon: float, category: str, key: tuple, pool, context: str,
                    defaults: dict[str, float]) -> tuple[float, str, str, list[str]]:
    """-> (levels, height_source, method, assumptions). Neighbour median first, then scenario defaults."""
    cos_lat = math.cos(math.radians(lat))
    near = []
    for plat, plon, plevels, pcat, pkey in pool:
        if pkey == key:
            continue
        d = math.hypot((plat - lat) * 111_195, (plon - lon) * 111_195 * cos_lat)
        if d <= NEIGHBOR_RADIUS_M:
            near.append((d, plevels, pcat))
    near.sort()
    same = [n for n in near if n[2] == category and category not in ("unknown", "other")][:NEIGHBOR_MAX_USED]
    if len(same) >= NEIGHBOR_MIN_SAME_TYPE:
        used, scope = same, f"same type ({category})"
    elif category in ("unknown", "residential", "other"):
        # mixed-type neighbours only for buildings whose own type gives no better rule
        close = [n for n in near if n[0] <= NEIGHBOR_RADIUS_M / 2][:NEIGHBOR_MAX_USED]
        used, scope = (close, "any type") if len(close) >= NEIGHBOR_MIN_ANY_TYPE else ([], "")
    else:
        used, scope = [], ""
    if used:
        levels = math.floor(_median([n[1] for n in used]) + 0.5)  # half up: 6.5 -> 7
        levels = max(1, levels)
        return levels, "estimated_from_nearby_levels", (
            f"median building:levels of {len(used)} nearest {scope} OSM buildings within "
            f"{max(n[0] for n in used):.0f} m (search radius {NEIGHBOR_RADIUS_M:g} m)"
        ), ["neighbouring buildings are assumed to be similar; this is not a measurement"]

    if category == "apartment":
        rule = "apartment"
    elif category == "house":
        rule = "house"
    elif category in ("school", "commercial", "garage"):
        rule = category
    elif category in ("unknown", "residential"):
        rule = {"urban": "urban_unknown" if category == "unknown" else "apartment",
                "suburban": "suburban_residential", "rural": "rural_residential"}.get(context, "general")
    else:
        rule = "general"
    levels = defaults.get(rule, defaults.get("general", 3))
    assumptions = [f"scenario assumption '{rule}' = {levels:g} levels (configurable, not data)",
                   f"area context: {context}"]
    if category == "unknown" and context in ("suburban", "rural"):
        assumptions.append("building type unknown: treated as residential")
    return levels, "assumed_default_levels", (
        f"default scenario: {rule} ({levels:g} levels); fewer than {NEIGHBOR_MIN_SAME_TYPE} same-type / "
        f"{NEIGHBOR_MIN_ANY_TYPE} any-type neighbours with known levels"
    ), assumptions


def analyse(elements: list[dict[str, Any]], latitude: float, longitude: float, radius_m: float, *,
            floor_height_m: float, floor_height_is_default: bool, select_id: tuple[str, int] | None = None,
            default_levels: dict[str, float] | None = None) -> dict[str, Any]:
    proj = LocalProjection(latitude, longitude)
    point_m = Point(0.0, 0.0)
    seen: set[tuple[str, int]] = set()
    buildings: list[dict[str, Any]] = []
    parts: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    excluded: dict[str, int] = {}
    total_objects = 0

    # cheap bounding-box pre-filter (large pre-loaded areas hold thousands of elements)
    dlat = (radius_m + 50) / 111_000
    dlon = (radius_m + 50) / (111_000 * max(0.1, math.cos(math.radians(latitude))))
    for element in elements:
        key = (element.get("type"), element.get("id"))
        if key in seen or key[0] not in ("way", "relation"):
            continue
        bounds = element.get("bounds")
        if isinstance(bounds, dict) and key != select_id and (
            bounds.get("minlat", -90) > latitude + dlat or bounds.get("maxlat", 90) < latitude - dlat
            or bounds.get("minlon", -180) > longitude + dlon or bounds.get("maxlon", 180) < longitude - dlon
        ):
            continue
        seen.add(key)
        kind = classify(element)
        if kind == "not_a_building":
            continue
        geom, problem = element_geometry(element)
        geom_m = proj.project(geom) if geom is not None else None
        if geom_m is not None:
            distance = 0.0 if geom_m.contains(point_m) else geom_m.distance(point_m)
            if distance > radius_m and (select_id is None or key != select_id):
                continue  # fetched with padding, outside the requested radius
        if kind == "part":
            if geom is not None:
                parts.append({"element": element, "geom": geom, "geom_m": geom_m})
            continue
        total_objects += 1
        if kind != "building":
            excluded[kind] = excluded.get(kind, 0) + 1
            continue
        if geom is None:
            invalid.append({"osm_type": key[0], "osm_id": key[1], "reason": problem})
            continue
        buildings.append({"element": element, "geom": geom, "geom_m": geom_m})

    # attach building:part elements to the outline that contains them (never counted as buildings)
    unattached_parts = 0
    for part in parts:
        rep = part["geom_m"].representative_point()
        owner = next((b for b in buildings if b["geom_m"].contains(rep)), None)
        if owner is None:
            unattached_parts += 1
        else:
            owner.setdefault("parts", []).append(part)

    records = [_record(b, proj, point_m, latitude, longitude, floor_height_m, floor_height_is_default)
               for b in buildings]
    records.sort(key=lambda r: (r["distance_to_boundary_m"], r["distance_to_centroid_m"]))

    context = area_context(records, radius_m)
    # Estimates only for buildings with NO recorded height, levels or part heights. Recorded fields
    # (levels, recorded_height_m, height_m, geometry) are never modified; the neighbour pool is built
    # from the original OSM tags only, so estimates never feed other estimates.
    unknown = [r for r in records if r["height"]["height_source"] == "unknown"]
    if unknown:
        pool = levels_pool(elements)
        defaults = default_levels or {"general": 3}
        for r in unknown:
            levels, source, method, assumptions = estimate_levels(
                r["centroid"]["latitude"], r["centroid"]["longitude"], building_category(r["building_type"]),
                (r["osm_type"], r["osm_id"]), pool, context["classification"], defaults)
            r["height"].update(
                estimated_levels=levels, estimated_height_m=round(levels * floor_height_m, 2),
                height_source=source, height_method=f"{method} x {floor_height_m:g} m per level",
                is_estimated=True,
                assumptions=assumptions + [
                    f"{floor_height_m:g} m per level ({'default' if floor_height_is_default else 'user'} assumption)"],
            )
    return {
        "context": context,
        "buildings": records,
        "invalid": invalid,
        "excluded": excluded,
        "total_objects": total_objects,
        "parts_total": len(parts),
        "parts_unattached": unattached_parts,
    }


def _record(b: dict[str, Any], proj: LocalProjection, point_m: Point, latitude: float, longitude: float,
            floor_height_m: float, floor_height_is_default: bool) -> dict[str, Any]:
    element, geom, geom_m = b["element"], b["geom"], b["geom_m"]
    tags = element.get("tags") or {}
    area, perimeter = geodesic_area_perimeter(geom)
    centroid = proj.unproject(geom_m.centroid)
    fwd_az, _, centroid_dist = GEOD.inv(longitude, latitude, centroid.x, centroid.y)
    contains = geom_m.contains(point_m)
    boundary_distance = geom_m.boundary.distance(point_m)

    height = resolve_height(tags, floor_height_m, floor_height_is_default)
    part_records = []
    for part in b.get("parts", []):
        ptags = part["element"].get("tags") or {}
        pheight = resolve_height(ptags, floor_height_m, floor_height_is_default)
        pmin, pmin_src = resolve_min_height(ptags, floor_height_m)
        parea, _ = geodesic_area_perimeter(part["geom"])
        part_records.append({
            "osm_type": part["element"]["type"], "osm_id": part["element"]["id"],
            "levels": parse_levels(ptags.get("building:levels")),
            "min_level": parse_levels(ptags.get("building:min_level")),
            "height_m": pheight["height_m"], "height_source": pheight["height_source"],
            "is_estimated": pheight["is_estimated"],
            "min_height_m": pmin, "min_height_source": pmin_src,
            "roof_shape": ptags.get("roof:shape"),
            "footprint_area_m2": round(parea, 1),
            "geometry": to_geojson(part["geom"]),
        })
    known_parts = [p for p in part_records if p["height_m"] is not None]
    if height["height_m"] is None and known_parts:
        top = max(known_parts, key=lambda p: p["height_m"])
        height.update(
            height_m=top["height_m"], height_source="osm_building_parts", is_estimated=top["is_estimated"],
            estimated_height_m=top["height_m"] if top["is_estimated"] else None,
            height_method=f"maximum height of {len(known_parts)} building:part element(s) "
                          f"({top['height_source']} of {top['osm_type']}/{top['osm_id']})",
        )
    min_height, min_source = resolve_min_height(tags, floor_height_m)

    return {
        "osm_type": element["type"],
        "osm_id": element["id"],
        "osm_url": f"https://www.openstreetmap.org/{element['type']}/{element['id']}",
        "name": tags.get("name"),
        "building_type": tags.get("building"),
        "geometry": to_geojson(geom),
        "geometry_type": "MultiPolygon" if isinstance(geom, MultiPolygon) else "Polygon",
        "holes": sum(len(p.interiors) for p in (geom.geoms if isinstance(geom, MultiPolygon) else [geom])),
        "centroid": {"latitude": round(centroid.y, 7), "longitude": round(centroid.x, 7)},
        "footprint_area_m2": round(area, 1),
        "perimeter_m": round(perimeter, 1),
        "contains_point": contains,
        "distance_to_boundary_m": round(0.0 if contains else boundary_distance, 2),
        "point_to_boundary_m": round(boundary_distance, 2),
        "distance_to_centroid_m": round(centroid_dist, 1),
        "bearing_from_point_deg": round(fwd_az % 360, 1),
        "direction_from_point": compass8(fwd_az % 360),
        "footprint_long_axis_bearing_deg": long_axis_bearing(geom_m),
        "levels": parse_levels(tags.get("building:levels")),
        "levels_underground": parse_levels(tags.get("building:levels:underground"), allow_zero=True),
        "min_level": parse_levels(tags.get("building:min_level")),
        "height": height,
        "min_height_m": min_height,
        "min_height_source": min_source,
        "roof": roof_info(tags),
        "parts": part_records,
        "osm_tags": {k: tags[k] for k in RELEVANT_TAGS if k in tags},
    }


def select(records: list[dict[str, Any]], tolerance_m: float = BOUNDARY_TOLERANCE_M) -> dict[str, Any]:
    """Point-in-polygon selection. Never falls back to the nearest building."""
    candidates = [r for r in records if r["contains_point"] or r["point_to_boundary_m"] <= tolerance_m]
    nearest = records[0] if records else None
    summary_nearest = None if nearest is None else {
        "osm_type": nearest["osm_type"], "osm_id": nearest["osm_id"],
        "distance_to_boundary_m": nearest["distance_to_boundary_m"],
        "direction_from_point": nearest["direction_from_point"],
    }
    if len(candidates) == 1:
        c = candidates[0]
        status = "inside" if c["contains_point"] and c["point_to_boundary_m"] > tolerance_m else "on_boundary"
        return {"status": status, "selected": c, "candidates": [], "nearest": summary_nearest}
    if len(candidates) > 1:
        return {
            "status": "multiple_matches", "selected": None, "nearest": summary_nearest,
            "candidates": [{"osm_type": c["osm_type"], "osm_id": c["osm_id"], "contains_point": c["contains_point"],
                            "point_to_boundary_m": c["point_to_boundary_m"],
                            "footprint_area_m2": c["footprint_area_m2"]} for c in candidates],
        }
    if records:
        return {"status": "outside_near_buildings", "selected": None, "candidates": [], "nearest": summary_nearest}
    return {"status": "no_buildings_recorded", "selected": None, "candidates": [], "nearest": None}
