"""Route options from the public OSRM server.

OSRM returns at most two or three alternatives and often fewer. The brief asks
for three, so when OSRM comes back short we build extra options by routing
through a via point pushed sideways off the fastest route's midpoint, then
keep only candidates that are genuinely different and not absurdly long.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

from django.conf import settings
from django.core.cache import cache

from ..geometry import LatLon, haversine_m, overlap_fraction, remove_spur, thin
from .http import UpstreamError, get_json

WANTED_ROUTES = 3
MAX_DETOUR_RATIO = 1.6  # reject via-point routes more than 60% longer than the fastest
MAX_OVERLAP = 0.8  # a new option must differ on at least 20% of its length
VIA_OFFSETS = (0.15, -0.15, 0.3, -0.3)  # sideways offset as a share of the trip's straight-line length


@dataclass
class RawRoute:
    coords: list[LatLon]
    seg_distance_m: list[float]
    seg_duration_s: list[float]
    distance_m: float
    duration_s: float
    summary: str
    source: str  # "osrm" or "via-point"
    notes: list[str] = field(default_factory=list)


def _parse_route(route: dict, source: str, via_split: bool = False) -> RawRoute:
    coords = [(c[1], c[0]) for c in route["geometry"]["coordinates"]]
    dists: list[float] = []
    durs: list[float] = []
    summaries = []
    for leg in route["legs"]:
        ann = leg.get("annotation") or {}
        dists.extend(ann.get("distance") or [])
        durs.extend(ann.get("duration") or [])
        if leg.get("summary"):
            summaries.append(leg["summary"])
    notes = []
    if via_split and len(route["legs"]) == 2 and len(dists) == len(coords) - 1:
        via_index = len(route["legs"][0]["annotation"]["distance"])
        before = len(coords)
        coords, dists, durs = remove_spur(coords, dists, durs, via_index)
        if len(coords) != before:
            notes.append("Removed an out-and-back spur at the via point.")
    distance = sum(dists) if dists else route["distance"]
    duration = sum(durs) if durs else route["duration"]
    # Unique road names in order, e.g. "I 35, US 287".
    names: list[str] = []
    for s in summaries:
        for part in s.replace(";", ",").split(","):
            part = part.strip()
            if part and part not in names:
                names.append(part)
    return RawRoute(coords, dists, durs, distance, duration, ", ".join(names[:3]), source, notes)


def _request(points: list[LatLon], alternatives: bool) -> list[dict]:
    path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)
    data = get_json(
        f"{settings.OSRM_BASE_URL}/route/v1/driving/{path}",
        {
            "alternatives": "3" if alternatives else "false",
            "overview": "full",
            "geometries": "geojson",
            "annotations": "distance,duration",
            "steps": "true",  # needed for leg summaries (main road names)
        },
        "Routing service (OSRM)",
        timeout=30,
    )
    if data.get("code") != "Ok" or not data.get("routes"):
        if data.get("code") == "NoRoute":
            raise UpstreamError("No drivable route was found between these places.")
        raise UpstreamError(f"Routing failed: {data.get('message') or data.get('code')}")
    return data["routes"]


def _via_candidates(base: RawRoute, origin: LatLon, dest: LatLon) -> list[LatLon]:
    """Points pushed perpendicular to the origin-destination line from the fastest route's midpoint."""
    half = base.distance_m / 2
    acc = 0.0
    mid = base.coords[len(base.coords) // 2]
    for i, d in enumerate(base.seg_distance_m):
        acc += d
        if acc >= half:
            mid = base.coords[i + 1]
            break
    cos_lat = math.cos(math.radians(mid[0]))
    # Direction of travel in a local flat frame (x = east km, y = north km).
    dx = (dest[1] - origin[1]) * 111.32 * cos_lat
    dy = (dest[0] - origin[0]) * 111.32
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length, dx / length  # unit normal (left of travel)
    straight_km = haversine_m(origin, dest) / 1000
    out = []
    for share in VIA_OFFSETS:
        off = share * straight_km
        out.append((mid[0] + ny * off / 111.32, mid[1] + nx * off / (111.32 * cos_lat)))
    return out


def get_routes(origin: LatLon, dest: LatLon) -> list[RawRoute]:
    key = "osrm:v2:" + hashlib.sha1(f"{origin[0]:.4f},{origin[1]:.4f};{dest[0]:.4f},{dest[1]:.4f}".encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached

    routes = [_parse_route(r, "osrm") for r in _request([origin, dest], alternatives=True)]
    routes = routes[:WANTED_ROUTES]

    if len(routes) < WANTED_ROUTES:
        fastest = routes[0]
        for via in _via_candidates(fastest, origin, dest):
            if len(routes) >= WANTED_ROUTES:
                break
            try:
                candidate = _parse_route(_request([origin, via, dest], alternatives=False)[0], "via-point", True)
            except UpstreamError:
                continue  # e.g. via point in a lake: just try the next one
            if candidate.distance_m > fastest.distance_m * MAX_DETOUR_RATIO:
                continue
            sample = thin(candidate.coords, 2000)
            existing = [p for r in routes for p in thin(r.coords, 1000)]
            if overlap_fraction(sample, existing) > MAX_OVERLAP:
                continue
            candidate.notes.insert(0, "Generated through a via point because the router returned fewer than 3 options.")
            routes.append(candidate)

    routes.sort(key=lambda r: r.duration_s)
    cache.set(key, routes, settings.ROUTE_CACHE_SECONDS)
    return routes
