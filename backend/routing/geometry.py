"""Polyline geometry: cumulative distance/time, checkpoint placement, ETAs.

Pure functions only. Coordinates are (lat, lon) tuples in degrees.
"""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from dataclasses import dataclass

EARTH_RADIUS_M = 6_371_008.8
METERS_PER_MILE = 1609.344

LatLon = tuple[float, float]


def haversine_m(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


@dataclass(frozen=True)
class RouteProfile:
    """A polyline with cumulative distance (m) and cumulative drive time (s) at each vertex."""

    coords: list[LatLon]
    cum_m: list[float]
    cum_s: list[float]

    @property
    def total_m(self) -> float:
        return self.cum_m[-1]

    @property
    def total_s(self) -> float:
        return self.cum_s[-1]


def build_profile(
    coords: list[LatLon],
    seg_distance_m: list[float] | None,
    seg_duration_s: list[float] | None,
    max_speed_mph: float | None = None,
    fallback_total_s: float | None = None,
) -> RouteProfile:
    """Build cumulative distance/time arrays.

    Uses the router's per-segment annotations when they line up with the
    geometry; otherwise falls back to haversine distances and spreads
    ``fallback_total_s`` proportionally to distance.

    ``max_speed_mph`` caps the speed on every segment (trucks are slower than
    the car profile the public router uses), which can only lengthen ETAs.
    """
    if len(coords) < 2:
        raise ValueError("A route needs at least two coordinates")
    n_seg = len(coords) - 1
    if seg_distance_m is None or len(seg_distance_m) != n_seg:
        seg_distance_m = [haversine_m(coords[i], coords[i + 1]) for i in range(n_seg)]
    if seg_duration_s is None or len(seg_duration_s) != n_seg:
        total_d = sum(seg_distance_m) or 1.0
        total_s = fallback_total_s if fallback_total_s is not None else total_d / 25.0
        seg_duration_s = [total_s * d / total_d for d in seg_distance_m]

    max_speed_mps = max_speed_mph * METERS_PER_MILE / 3600 if max_speed_mph else None
    cum_m = [0.0]
    cum_s = [0.0]
    for d, t in zip(seg_distance_m, seg_duration_s):
        if max_speed_mps:
            t = max(t, d / max_speed_mps)
        cum_m.append(cum_m[-1] + d)
        cum_s.append(cum_s[-1] + t)
    return RouteProfile(list(coords), cum_m, cum_s)


def _locate(cum: list[float], value: float) -> tuple[int, float]:
    """Index i and fraction f such that value lies f of the way from cum[i] to cum[i+1]."""
    if value <= cum[0]:
        return 0, 0.0
    if value >= cum[-1]:
        return len(cum) - 2, 1.0
    i = bisect_right(cum, value) - 1
    span = cum[i + 1] - cum[i]
    f = 0.0 if span <= 0 else (value - cum[i]) / span
    return i, f


def point_at_distance(profile: RouteProfile, distance_m: float) -> LatLon:
    i, f = _locate(profile.cum_m, distance_m)
    a, b = profile.coords[i], profile.coords[i + 1]
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)


def time_at_distance(profile: RouteProfile, distance_m: float) -> float:
    """Elapsed drive seconds to reach ``distance_m`` (linear within a segment)."""
    i, f = _locate(profile.cum_m, distance_m)
    return profile.cum_s[i] + (profile.cum_s[i + 1] - profile.cum_s[i]) * f


def point_at_time(profile: RouteProfile, elapsed_s: float) -> LatLon:
    """Where the truck is after ``elapsed_s`` seconds of driving (clamped to the ends)."""
    i, f = _locate(profile.cum_s, elapsed_s)
    a, b = profile.coords[i], profile.coords[i + 1]
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)


def checkpoint_distances(total_m: float, interval_m: float) -> list[float]:
    """Origin, every ``interval_m`` along the route, and the destination.

    The destination is always included; a regular checkpoint is dropped if it
    would sit within 1% of an interval of the destination (avoids duplicates).
    """
    if interval_m <= 0:
        raise ValueError("interval must be positive")
    distances = [0.0]
    d = interval_m
    while d < total_m - interval_m * 0.01:
        distances.append(d)
        d += interval_m
    if total_m > 0:
        distances.append(total_m)
    return distances


def represented_lengths(distances: list[float]) -> list[float]:
    """Route length each checkpoint stands for (midpoint to midpoint).

    The origin covers the first half-interval, the destination the last
    half-interval, every other checkpoint half the gap on each side. The
    lengths always sum to the route length, so "miles at each level" add up.
    """
    n = len(distances)
    if n == 0:
        return []
    if n == 1:
        return [0.0]
    out = []
    for i in range(n):
        left = distances[i] if i == 0 else (distances[i] + distances[i - 1]) / 2
        right = distances[i] if i == n - 1 else (distances[i] + distances[i + 1]) / 2
        out.append(right - left)
    return out


def decimate(profile: RouteProfile, min_spacing_m: float) -> list[LatLon]:
    """Thin the polyline for drawing: keep a vertex every ``min_spacing_m`` plus both ends."""
    out = [profile.coords[0]]
    last = 0.0
    for c, d in zip(profile.coords[1:-1], profile.cum_m[1:-1]):
        if d - last >= min_spacing_m:
            out.append(c)
            last = d
    out.append(profile.coords[-1])
    return out


def remove_spur(
    coords: list[LatLon],
    seg_distance_m: list[float],
    seg_duration_s: list[float],
    via_index: int,
    tolerance_m: float = 25.0,
) -> tuple[list[LatLon], list[float], list[float]]:
    """Cut an out-and-back detour around a via point.

    When a via point snaps to a side road the router drives in and straight
    back out. Those vertices mirror each other around ``via_index``; walk
    outwards while they match and drop the retraced part (and its time).
    """
    n = len(coords)
    k = 0
    while (
        via_index - k - 1 >= 0
        and via_index + k + 1 < n
        and haversine_m(coords[via_index - k - 1], coords[via_index + k + 1]) <= tolerance_m
    ):
        k += 1
    if k == 0:
        return coords, seg_distance_m, seg_duration_s
    v = via_index
    return (
        coords[: v - k + 1] + coords[v + k + 1 :],
        seg_distance_m[: v - k] + seg_distance_m[v + k :],
        seg_duration_s[: v - k] + seg_duration_s[v + k :],
    )


def overlap_fraction(candidate: list[LatLon], existing: list[LatLon], tolerance_km: float = 1.5) -> float:
    """Share of ``candidate`` points lying within ``tolerance_km`` of any ``existing`` point.

    Uses a coarse spatial hash so it stays fast for thousands of points.
    """
    if not candidate:
        return 0.0
    cell = tolerance_km / 111.32  # degrees of latitude per cell
    buckets: dict[tuple[int, int], list[LatLon]] = {}
    for p in existing:
        buckets.setdefault((int(p[0] // cell), int(p[1] // cell)), []).append(p)
    hits = 0
    for p in candidate:
        ci, cj = int(p[0] // cell), int(p[1] // cell)
        found = False
        # Longitude cells are narrower than tolerance away from the equator, so
        # search a wider window in longitude (good to ~70 degrees latitude).
        for di in (-1, 0, 1):
            for dj in (-3, -2, -1, 0, 1, 2, 3):
                for q in buckets.get((ci + di, cj + dj), ()):
                    if haversine_m(p, q) <= tolerance_km * 1000:
                        found = True
                        break
                if found:
                    break
            if found:
                break
        hits += found
    return hits / len(candidate)


def thin(points: list[LatLon], min_spacing_m: float) -> list[LatLon]:
    """Drop vertices closer than ``min_spacing_m`` to the last kept one (ends always kept)."""
    if len(points) <= 2:
        return list(points)
    # Equirectangular approximation: plenty for a drawing tolerance and ~5x cheaper than haversine.
    k = math.pi / 180 * EARTH_RADIUS_M
    min2 = min_spacing_m * min_spacing_m
    out = [points[0]]
    for p in points[1:-1]:
        q = out[-1]
        dy = (p[0] - q[0]) * k
        dx = (p[1] - q[1]) * k * math.cos(math.radians(q[0]))
        if dx * dx + dy * dy >= min2:
            out.append(p)
    out.append(points[-1])
    return out


def slice_between(profile: RouteProfile, start_m: float, end_m: float) -> list[LatLon]:
    """Sub-polyline between two distances (used to colour a route by checkpoint risk)."""
    start_m = max(0.0, start_m)
    end_m = min(profile.total_m, end_m)
    if end_m <= start_m:
        p = point_at_distance(profile, start_m)
        return [p, p]
    i0 = bisect_right(profile.cum_m, start_m)
    i1 = bisect_left(profile.cum_m, end_m)
    return [point_at_distance(profile, start_m), *profile.coords[i0:i1], point_at_distance(profile, end_m)]
