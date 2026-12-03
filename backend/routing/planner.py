"""Trip planning: ties routing, weather, risk, ranking and the heatmap together.

This is the only module that combines I/O (services) with the pure logic in
``geometry``, ``risk``, ``ranking`` and ``heatmap``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings

from . import geometry as geo
from .heatmap import build_corridor_grid, encode_layer
from .ranking import RouteSummary, explain, rank, summarize
from .risk import RiskLevel, apply_load_rules, assess, assess_level, classify_rain, classify_snow, classify_wind
from .services import osrm, weather
from .services.http import UpstreamError

HEATMAP_HOURS = 48
ROUTE_LETTERS = "ABCDE"


class PlanError(Exception):
    """Invalid trip request (shown to the user as a 400)."""


@dataclass(frozen=True)
class TripRequest:
    origin: geo.LatLon
    origin_label: str
    destination: geo.LatLon
    destination_label: str
    departure_local: datetime  # naive, wall-clock time at the origin
    load_lb: float
    interval_mi: int


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(round(ts), UTC).isoformat().replace("+00:00", "Z")


def _pt(p: geo.LatLon) -> list[float]:
    return [round(p[0], 5), round(p[1], 5)]


def _resolve_departure(req: TripRequest, tz_name: str) -> tuple[datetime, str]:
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        tz, tz_name = ZoneInfo("UTC"), "UTC"
    departure = req.departure_local.replace(tzinfo=tz).astimezone(UTC)
    now = datetime.now(UTC)
    if departure < now - timedelta(hours=1):
        raise PlanError("Departure time is in the past (at the origin's local time).")
    if departure > now + timedelta(days=settings.MAX_DEPARTURE_DAYS_AHEAD):
        raise PlanError(
            f"Departure must be within {settings.MAX_DEPARTURE_DAYS_AHEAD} days so the trip fits in the forecast."
        )
    return departure, tz_name


def _segments(profile: geo.RouteProfile, distances: list[float], levels: list[RiskLevel | None]) -> list[dict]:
    """Route split into runs of equal checkpoint level (midpoint to midpoint), for colouring the line."""
    runs: list[dict] = []
    n = len(distances)
    for i in range(n):
        start = distances[i] if i == 0 else (distances[i - 1] + distances[i]) / 2
        end = distances[i] if i == n - 1 else (distances[i] + distances[i + 1]) / 2
        key = levels[i].key if levels[i] is not None else "unknown"
        if runs and runs[-1]["level"] == key:
            runs[-1]["end"] = end
        else:
            runs.append({"level": key, "start": start, "end": end})
    return [
        {"level": r["level"], "path": [_pt(p) for p in geo.thin(geo.slice_between(profile, r["start"], r["end"]), 400)]}
        for r in runs
        if r["end"] > r["start"]
    ]


def _stats(summary: RouteSummary) -> dict:
    return {
        "miles_by_level": {lv.key: round(summary.miles_by_level[lv], 1) for lv in RiskLevel},
        "unknown_miles": round(summary.unknown_miles, 1),
        "average_risk": None if summary.average_risk is None else round(summary.average_risk, 2),
        "worst_level": summary.worst_level.key if summary.worst_level is not None else None,
    }


def plan_trip(req: TripRequest) -> dict:
    if geo.haversine_m(req.origin, req.destination) < 1000:
        raise PlanError("Origin and destination are the same place.")

    raw_routes = osrm.get_routes(req.origin, req.destination)
    profiles = [
        geo.build_profile(r.coords, r.seg_distance_m, r.seg_duration_s, settings.TRUCK_MAX_SPEED_MPH, r.duration_s)
        for r in raw_routes
    ]
    # Fastest (truck time) first, so letters read A = fastest.
    order = sorted(range(len(raw_routes)), key=lambda i: profiles[i].total_s)
    raw_routes = [raw_routes[i] for i in order]
    profiles = [profiles[i] for i in order]

    interval_m = req.interval_mi * geo.METERS_PER_MILE
    cp_distances = [geo.checkpoint_distances(p.total_m, interval_m) for p in profiles]
    cp_points = [[geo.point_at_distance(p, d) for d in ds] for p, ds in zip(profiles, cp_distances)]

    corridor = [pt for p in profiles for pt in geo.decimate(p, 10_000)]
    grid = build_corridor_grid(
        corridor, buffer_km=settings.HEATMAP_BUFFER_KM, max_corridor_cells=settings.HEATMAP_MAX_CELLS
    )

    # Batched, cached weather lookups. Checkpoints first: they drive the
    # recommendation. The heatmap is a nice-to-have, so if the weather API's
    # quota runs out there, the trip still comes back without it.
    flat_points = [pt for pts in cp_points for pt in pts]
    forecasts = weather.get_forecasts(flat_points)
    cp_forecasts: list[list[weather.Forecast]] = []
    k = 0
    for pts in cp_points:
        cp_forecasts.append(forecasts[k : k + len(pts)])
        k += len(pts)
    heatmap_warning = None
    try:
        cell_forecasts = weather.get_forecasts(grid.centers)
    except UpstreamError as exc:
        cell_forecasts = None
        heatmap_warning = f"Heatmap unavailable: {exc}"

    departure, tz_name = _resolve_departure(req, cp_forecasts[0][0].timezone)
    dep_ts = departure.timestamp()
    hour0 = math.floor(dep_ts / 3600) * 3600

    routes_out = []
    summaries = []
    for idx, (raw, profile, distances, points, fcs) in enumerate(
        zip(raw_routes, profiles, cp_distances, cp_points, cp_forecasts)
    ):
        lengths = geo.represented_lengths(distances)
        levels: list[RiskLevel | None] = []
        checkpoints = []
        for i, (d, p, fc, length) in enumerate(zip(distances, points, fcs, lengths)):
            eta = dep_ts + geo.time_at_distance(profile, d)
            wx = fc.at(eta)
            cp = {
                "index": i,
                "mile": round(d / geo.METERS_PER_MILE, 1),
                "represents_mi": round(length / geo.METERS_PER_MILE, 1),
                "lat": round(p[0], 5),
                "lon": round(p[1], 5),
                "eta": _iso(eta),
                "kind": "origin" if i == 0 else "destination" if i == len(distances) - 1 else "checkpoint",
            }
            if wx is None:
                levels.append(None)
                cp.update(level="unknown", reasons=["ETA is beyond the forecast horizon"], weather=None)
            else:
                r = assess(wx["wind_mph"], wx["rain_in_hr"], wx["snow_in_hr"], req.load_lb)
                levels.append(r.level)
                cp.update(
                    level=r.level.key,
                    weather=wx,
                    wind_level=r.wind_level.key,
                    rain_level=r.rain_level.key,
                    snow_level=r.snow_level.key,
                    load_rule=r.load_rule,
                    reasons=r.reasons,
                )
            checkpoints.append(cp)

        summary = summarize(levels, lengths, profile.total_m, profile.total_s)
        summaries.append(summary)
        positions = []
        for h in range(HEATMAP_HOURS + 1):
            elapsed = hour0 + h * 3600 - dep_ts
            if elapsed < 0:
                positions.append({"state": "not_departed", "at": _pt(profile.coords[0])})
            elif elapsed >= profile.total_s:
                positions.append({"state": "arrived", "at": _pt(profile.coords[-1])})
            else:
                positions.append({"state": "driving", "at": _pt(geo.point_at_time(profile, elapsed))})

        routes_out.append(
            {
                "id": ROUTE_LETTERS[idx],
                "name": f"Route {ROUTE_LETTERS[idx]}",
                "via": raw.summary,
                "source": raw.source,
                "notes": raw.notes,
                "distance_mi": round(profile.total_m / geo.METERS_PER_MILE, 1),
                "duration_s": round(profile.total_s),
                "router_duration_s": round(raw.duration_s),
                "arrival": _iso(dep_ts + profile.total_s),
                "path": [_pt(p) for p in geo.decimate(profile, 500)],
                "segments": _segments(profile, distances, levels),
                "checkpoints": checkpoints,
                "stats": _stats(summary),
                "positions": positions,
            }
        )

    order = rank(summaries)
    best = order[0]
    for position, i in enumerate(order):
        routes_out[i]["rank"] = position + 1
        routes_out[i]["recommended"] = i == best
        best_name = routes_out[best]["name"]
        if i == best:
            routes_out[i]["reasons"] = [
                explain(summaries[best], summaries[j], best_name, routes_out[j]["name"]) for j in order[1:]
            ]
        else:
            routes_out[i]["reasons"] = [explain(summaries[best], summaries[i], best_name, routes_out[i]["name"])]

    warnings = []
    if all(s.no_travel_miles > 0 for s in summaries):
        warnings.append("Every route crosses No Travel conditions at this departure time. Consider delaying the trip.")
    elif summaries[best].no_travel_miles > 0:
        warnings.append("The recommended route still crosses No Travel conditions.")
    if any(s.unknown_miles > 0 for s in summaries):
        warnings.append("Part of the trip is beyond the weather forecast horizon; those miles are shown as unknown.")
    if heatmap_warning:
        warnings.append(heatmap_warning)
    if any(r.source == "via-point" for r in raw_routes):
        warnings.append("The router returned fewer than 3 options, so extra options were generated via a detour point.")

    return {
        "origin": {"label": req.origin_label, "lat": req.origin[0], "lon": req.origin[1]},
        "destination": {"label": req.destination_label, "lat": req.destination[0], "lon": req.destination[1]},
        "timezone": tz_name,
        "departure": _iso(dep_ts),
        "load_lb": req.load_lb,
        "interval_mi": req.interval_mi,
        "truck_max_speed_mph": settings.TRUCK_MAX_SPEED_MPH,
        "recommended_id": routes_out[best]["id"],
        "warnings": warnings,
        "routes": routes_out,
        "heatmap": _heatmap(grid, cell_forecasts, hour0, req.load_lb) if cell_forecasts else None,
    }


def _heatmap(grid, cell_forecasts: list[weather.Forecast], hour0: int, load_lb: float) -> dict:
    """Risk per corridor cell for every hour 0..48 after departure, encoded one char per cell."""
    layers: dict[str, list[str]] = {"risk": [], "wind": [], "rain": [], "snow": []}
    for h in range(HEATMAP_HOURS + 1):
        t = hour0 + h * 3600
        risk, wind, rain, snow = [], [], [], []
        for fc in cell_forecasts:
            wx = fc.at(t)
            if wx is None:
                risk.append(None)
                wind.append(None)
                rain.append(None)
                snow.append(None)
                continue
            risk.append(assess_level(wx["wind_mph"], wx["rain_in_hr"], wx["snow_in_hr"], load_lb))
            wl, _ = apply_load_rules(classify_wind(wx["wind_mph"]), wx["wind_mph"], load_lb)
            wind.append(int(wl))
            rain.append(int(classify_rain(wx["rain_in_hr"])))
            snow.append(int(classify_snow(wx["snow_in_hr"])))
        layers["risk"].append(encode_layer(grid, risk))
        layers["wind"].append(encode_layer(grid, wind))
        layers["rain"].append(encode_layer(grid, rain))
        layers["snow"].append(encode_layer(grid, snow))
    return {
        "bounds": [[grid.south, grid.west], [grid.north, grid.east]],
        "rows": grid.rows,
        "cols": grid.cols,
        "cells": len(grid.cells),
        "start": _iso(hour0),
        "hours": HEATMAP_HOURS,
        "layers": layers,
    }
