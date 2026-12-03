"""Corridor grid for the weather heatmap.

The grid covers the bounding box of all routes plus a buffer. Rows are evenly
spaced in Web Mercator Y (not latitude) so that, when the frontend stretches
the grid into a Leaflet image overlay, every cell lands exactly where it
belongs on the Mercator map. Only cells within ``buffer_km`` of a route are
"in the corridor"; the rest stay transparent and are never sent to the
weather API.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .geometry import LatLon

KM_PER_DEG_LAT = 111.32


def lat_to_merc_y(lat: float) -> float:
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def merc_y_to_lat(y: float) -> float:
    return math.degrees(2 * math.atan(math.exp(y)) - math.pi / 2)


@dataclass(frozen=True)
class CorridorGrid:
    south: float
    west: float
    north: float
    east: float
    rows: int
    cols: int
    # Row-major (row 0 = north) cell indices that are inside the corridor.
    cells: list[int]
    centers: list[LatLon]  # centre of each corridor cell, same order as ``cells``


def build_corridor_grid(
    route_points: list[LatLon],
    buffer_km: float = 60.0,
    max_corridor_cells: int = 400,
    min_cell_deg: float = 0.1,
) -> CorridorGrid:
    """Grid over the routes' bounding box; keep cells whose centre is within ``buffer_km`` of a route.

    The cell size starts at ``min_cell_deg`` and grows until the corridor has
    at most ``max_corridor_cells`` cells, which bounds weather API usage for
    long trips while keeping short trips detailed.
    """
    if not route_points:
        raise ValueError("route_points is empty")
    lats = [p[0] for p in route_points]
    lons = [p[1] for p in route_points]
    mid_lat = (min(lats) + max(lats)) / 2
    pad_lat = buffer_km / KM_PER_DEG_LAT
    pad_lon = buffer_km / (KM_PER_DEG_LAT * max(0.2, math.cos(math.radians(mid_lat))))
    south, north = min(lats) - pad_lat, max(lats) + pad_lat
    west, east = min(lons) - pad_lon, max(lons) + pad_lon

    # First guess from the corridor's approximate area (length x 2 buffers),
    # then grow until the budget holds. Usually one or two passes.
    length_km = sum(
        math.hypot((b[0] - a[0]) * KM_PER_DEG_LAT, (b[1] - a[1]) * KM_PER_DEG_LAT * math.cos(math.radians(mid_lat)))
        for a, b in zip(route_points, route_points[1:])
    )
    area_deg2 = (length_km * 2 * buffer_km + math.pi * buffer_km**2) / (
        KM_PER_DEG_LAT**2 * math.cos(math.radians(mid_lat))
    )
    cell = max(min_cell_deg, math.sqrt(area_deg2 / max_corridor_cells))
    while True:
        grid = _grid(route_points, south, west, north, east, cell, buffer_km, mid_lat)
        if len(grid.cells) <= max_corridor_cells:
            return grid
        cell *= max(1.05, math.sqrt(len(grid.cells) / max_corridor_cells))


def _grid(
    route_points: list[LatLon],
    south: float,
    west: float,
    north: float,
    east: float,
    cell: float,
    buffer_km: float,
    mid_lat: float,
) -> CorridorGrid:
    cols = max(1, math.ceil((east - west) / cell))
    rows = max(1, math.ceil((north - south) / cell))
    y_n, y_s = lat_to_merc_y(north), lat_to_merc_y(south)
    col_w = (east - west) / cols
    row_h = (y_n - y_s) / rows

    # Equirectangular distance is accurate to well under 1% at corridor scale
    # and far cheaper than haversine for (cells x route samples) checks.
    cos_mid = math.cos(math.radians(mid_lat))
    pts = [(p[0] * KM_PER_DEG_LAT, p[1] * KM_PER_DEG_LAT * cos_mid) for p in route_points]
    buf2 = buffer_km * buffer_km
    # Spatial hash with buffer-sized buckets: a cell only checks the 3x3 buckets around it.
    buckets: dict[tuple[int, int], list[tuple[float, float]]] = {}
    for py, px in pts:
        buckets.setdefault((int(py // buffer_km), int(px // buffer_km)), []).append((py, px))

    def near_route(cy: float, cx: float) -> bool:
        bi, bj = int(cy // buffer_km), int(cx // buffer_km)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for py, px in buckets.get((bi + di, bj + dj), ()):
                    if (cy - py) ** 2 + (cx - px) ** 2 <= buf2:
                        return True
        return False

    cells: list[int] = []
    centers: list[LatLon] = []
    for r in range(rows):
        lat = merc_y_to_lat(y_n - (r + 0.5) * row_h)
        cy = lat * KM_PER_DEG_LAT
        for c in range(cols):
            lon = west + (c + 0.5) * col_w
            cx = lon * KM_PER_DEG_LAT * cos_mid
            if near_route(cy, cx):
                cells.append(r * cols + c)
                centers.append((lat, lon))
    return CorridorGrid(south, west, north, east, rows, cols, cells, centers)


def encode_layer(grid: CorridorGrid, levels: list[int | None]) -> str:
    """One character per grid cell, row-major: '.' outside corridor, '0'-'4' level, '?' no data."""
    out = ["."] * (grid.rows * grid.cols)
    for idx, level in zip(grid.cells, levels):
        out[idx] = "?" if level is None else str(level)
    return "".join(out)
