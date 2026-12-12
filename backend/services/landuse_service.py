"""Recorded green areas and building density inside an analysis circle (OSM geometry only).

- Areas in a local azimuthal equidistant projection centred on the point (metres; distortion negligible
  at <= a few km). Geometries are clipped to the analysis circle; overlapping geometries are merged
  (union) so no area is counted twice. Ratios therefore never exceed 1.
- Green ratio = coverage of OSM-recorded green polygons. It is NOT a satellite vegetation measurement.
- recreation_ground and agricultural land are reported separately and are NOT part of the green total.
  Single trees (natural=tree) are not areas and are never used.
- Building density reuses buildings_service.analyse records and its urban/suburban/rural thresholds.
"""

from __future__ import annotations

from typing import Any

import shapely
from shapely.geometry import GeometryCollection, MultiPolygon, Point, Polygon, shape

from services.buildings_service import (
    LocalProjection,
    classify_density,
    element_geometry,
    geodesic_area_perimeter,
    to_geojson,
)
from services.shadow_service import height_used, reliability

CIRCLE_SEGMENTS = 128  # per quarter circle; polygon area differs from pi*r^2 by < 0.001 %

# (tag key, tag value) -> category
CATEGORY_BY_TAG: dict[tuple[str, str], str] = {
    ("leisure", "park"): "park",
    ("leisure", "garden"): "garden",
    ("landuse", "forest"): "forest",
    ("natural", "wood"): "forest",
    ("landuse", "grass"): "grass_meadow",
    ("landuse", "meadow"): "grass_meadow",
    ("natural", "grassland"): "grass_meadow",
    ("natural", "scrub"): "scrub",
    ("landuse", "recreation_ground"): "recreation_ground",
    ("landuse", "farmland"): "agricultural",
    ("landuse", "orchard"): "agricultural",
    ("landuse", "vineyard"): "agricultural",
    ("landuse", "greenhouse_horticulture"): "agricultural",
    ("landuse", "plant_nursery"): "agricultural",
}
GREEN_CATEGORIES = ("park", "garden", "forest", "grass_meadow", "scrub")
OTHER_GREEN = ("garden", "grass_meadow", "scrub")  # "meadow and other green"
SEPARATE_CATEGORIES = ("recreation_ground", "agricultural")
ALL_CATEGORIES = GREEN_CATEGORIES + SEPARATE_CATEGORIES
RELEVANT_TAGS = ("name", "leisure", "landuse", "natural", "access", "operator")


def categories_of(tags: dict[str, str]) -> list[str]:
    found = {CATEGORY_BY_TAG[(k, tags[k])] for k in ("leisure", "landuse", "natural")
             if (k, tags.get(k)) in CATEGORY_BY_TAG}
    return [c for c in ALL_CATEGORIES if c in found]


def _polygons(geom) -> Polygon | MultiPolygon | None:
    """Keep only areal parts of an intersection result."""
    if geom.is_empty:
        return None
    if isinstance(geom, (Polygon, MultiPolygon)):
        return geom if geom.area > 0 else None
    if isinstance(geom, GeometryCollection):
        polys = [g for g in geom.geoms if isinstance(g, (Polygon, MultiPolygon)) and g.area > 0]
        return _polygons(shapely.union_all(polys)) if polys else None
    return None


def _union_area(geoms: list) -> float:
    return float(shapely.union_all(geoms).area) if geoms else 0.0


def _rnd(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(value, digits)


def analysis_circle(radius_m: float) -> Polygon:
    return Point(0.0, 0.0).buffer(radius_m, quad_segs=CIRCLE_SEGMENTS)


def analyse_green(elements: list[dict[str, Any]], latitude: float, longitude: float, radius_m: float, *,
                  search_radius_m: float, include_geometry: bool = False) -> dict[str, Any]:
    """Green-area coverage of the analysis circle.

    search_radius_m: radius around the point that the fetched data fully covers (nearest-distance
    results beyond it are unknown, not absent).
    """
    proj = LocalProjection(latitude, longitude)
    circle = analysis_circle(radius_m)
    origin = Point(0.0, 0.0)
    clipped_by_cat: dict[str, list] = {c: [] for c in ALL_CATEGORIES}
    count_by_cat = dict.fromkeys(ALL_CATEGORIES, 0)
    features, invalid = [], []
    nearest = {"green": None, "park": None}

    for element in elements:
        tags = element.get("tags") or {}
        cats = categories_of(tags)
        if not cats:
            continue
        geom, reason = element_geometry(element)
        if geom is None:
            invalid.append({"osm_type": element.get("type"), "osm_id": element.get("id"), "reason": reason})
            continue
        geom_m = proj.project(geom)
        distance = geom_m.distance(origin)
        is_green = any(c in GREEN_CATEGORIES for c in cats)
        if distance <= search_radius_m:
            if is_green and (nearest["green"] is None or distance < nearest["green"]["distance_m"]):
                nearest["green"] = {"osm_type": element["type"], "osm_id": element["id"], "distance_m": distance,
                                    "name": tags.get("name"), "categories": cats}
            if "park" in cats and (nearest["park"] is None or distance < nearest["park"]["distance_m"]):
                nearest["park"] = {"osm_type": element["type"], "osm_id": element["id"], "distance_m": distance,
                                   "name": tags.get("name"), "categories": cats}
        clipped = _polygons(geom_m.intersection(circle))
        if clipped is None:
            continue
        for c in cats:
            clipped_by_cat[c].append(clipped)
            count_by_cat[c] += 1
        feature = {
            "osm_type": element["type"], "osm_id": element["id"],
            "osm_url": f"https://www.openstreetmap.org/{element['type']}/{element['id']}",
            "name": tags.get("name"), "categories": cats, "counted_in_green_total": is_green,
            "area_in_circle_m2": round(clipped.area, 1),
            "total_area_m2": round(geodesic_area_perimeter(geom)[0], 1),
            "is_clipped": clipped.area < geom_m.area - 0.01,
            "distance_m": round(distance, 1),
            "geometry_type": "MultiPolygon" if isinstance(geom, MultiPolygon) else "Polygon",
            "osm_tags": {k: tags[k] for k in RELEVANT_TAGS if k in tags},
        }
        if include_geometry:
            feature["geometry"] = to_geojson(proj.unproject(clipped))
        features.append(feature)

    circle_area = circle.area
    cat_area = {c: _union_area(clipped_by_cat[c]) for c in ALL_CATEGORIES}
    green_geoms = [g for c in GREEN_CATEGORIES for g in clipped_by_cat[c]]
    green_area = min(_union_area(green_geoms), circle_area)
    other_area = _union_area([g for c in OTHER_GREEN for g in clipped_by_cat[c]])
    sum_green_categories = sum(cat_area[c] for c in GREEN_CATEGORIES)
    features.sort(key=lambda f: -f["area_in_circle_m2"])

    def near(entry):
        return None if entry is None else {**entry, "distance_m": round(entry["distance_m"], 1)}

    return {
        "analysis_radius_m": radius_m,
        "analysis_area_m2": round(circle_area, 1),
        "green_area_m2": round(green_area, 1),
        "green_ratio": round(green_area / circle_area, 4),
        "green_ratio_percent": round(100 * green_area / circle_area, 2),
        "park_area_m2": round(cat_area["park"], 1),
        "forest_area_m2": round(cat_area["forest"], 1),
        "meadow_and_other_green_m2": round(other_area, 1),
        "green_feature_count": sum(1 for f in features if f["counted_in_green_total"]),
        "nearest_green_distance_m": _rnd(nearest["green"] and nearest["green"]["distance_m"]),
        "nearest_park_distance_m": _rnd(nearest["park"] and nearest["park"]["distance_m"]),
        "nearest_green": near(nearest["green"]),
        "nearest_park": near(nearest["park"]),
        "nearest_search_radius_m": round(search_radius_m, 1),
        "categories": {
            c: {"area_m2": round(cat_area[c], 1), "ratio": round(cat_area[c] / circle_area, 4),
                "feature_count": count_by_cat[c], "counted_in_green_total": c in GREEN_CATEGORIES}
            for c in ALL_CATEGORIES
        },
        "category_overlap_m2": round(max(0.0, sum_green_categories - green_area), 1),
        "area_method": ("Geometries clipped to the analysis circle and merged with a union per category and for "
                        "the total: overlapping areas count once. A place tagged in two categories (e.g. a wood "
                        "inside a park) appears in both category areas but once in green_area_m2, so the "
                        "category sum can exceed the total by category_overlap_m2."),
        "features": features,
        "invalid_geometries": invalid,
    }


def analyse_density(records: list[dict[str, Any]], latitude: float, longitude: float,
                    radius_m: float) -> dict[str, Any]:
    """Building count, merged footprint coverage and heights inside the analysis circle."""
    proj = LocalProjection(latitude, longitude)
    circle = analysis_circle(radius_m)
    circle_area = circle.area
    clipped, inside = [], []
    for r in records:
        if r.get("geometry") is None:
            continue
        part = _polygons(proj.project(shape(r["geometry"])).intersection(circle))
        if part is not None:
            clipped.append(part)
            inside.append(r)

    built_area = min(_union_area(clipped), circle_area)
    hectares = circle_area / 10_000
    density = len(inside) / hectares
    coverage = built_area / circle_area

    heights_all, heights_osm, levels_all = [], [], []
    dist = dict.fromkeys(("recorded", "from_recorded_levels", "estimated_from_neighbours",
                          "scenario_assumption", "unknown"), 0)
    levels_recorded = 0
    for r in inside:
        h, source = height_used(r)
        rel = reliability(source) if h is not None else "unknown"
        dist[rel] += 1
        if h is not None:
            heights_all.append(h)
            if rel in ("recorded", "from_recorded_levels"):
                heights_osm.append(h)
        if r.get("levels") is not None:
            levels_all.append(r["levels"])
            levels_recorded += 1
        elif r["height"].get("estimated_levels") is not None:
            levels_all.append(r["height"]["estimated_levels"])

    def avg(values):
        return round(sum(values) / len(values), 2) if values else None

    return {
        "analysis_radius_m": radius_m,
        "analysis_area_m2": round(circle_area, 1),
        "building_count": len(inside),
        "built_up_area_m2": round(built_area, 1),
        "built_up_ratio": round(coverage, 4),
        "built_up_ratio_percent": round(100 * coverage, 2),
        "buildings_per_ha": round(density, 2),
        "average_height_m": avg(heights_all),
        "average_height_basis": (None if not heights_all else
                                 f"{len(heights_all)} buildings: height_m if recorded/derived, else estimated_height_m "
                                 f"({len(heights_all) - len(heights_osm)} of them estimated or assumed)"),
        "average_height_osm_only_m": avg(heights_osm),
        "average_height_osm_only_count": len(heights_osm),
        "average_levels": avg(levels_all),
        "average_levels_recorded_count": levels_recorded,
        "height_distribution": dist,
        "classification": classify_density(density, coverage),
        "classification_method": ("Same thresholds as buildings area_context (urban >= 3 buildings/ha or "
                                  ">= 15 % coverage; rural < 0.5/ha and < 3 %), applied to the analysis radius "
                                  "with merged, clipped footprints. Missing OSM buildings bias towards rural."),
    }
