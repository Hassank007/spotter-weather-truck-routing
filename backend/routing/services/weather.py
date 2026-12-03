"""Hourly forecasts from Open-Meteo, batched and cached per rounded location.

Units requested from the API: wind in mph, precipitation in inches. Open-Meteo
hourly ``rain``, ``showers`` and ``snowfall`` are totals for the preceding
hour, so they are already in/hr. Rain intensity = rain + showers (large-scale
plus convective rain); ``snowfall`` is snow depth, not water equivalent,
which matches the brief's in/hr snow bands.
"""

from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from ..geometry import LatLon
from .http import UpstreamError, get_json

HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
BATCH_SIZE = 100
ROUND_DEG = 0.1  # ~11 km cells: at most ~5.5 km from the true point, close to the GFS grid; dedupes nearby points


@dataclass(frozen=True)
class Forecast:
    start: int  # unix seconds (UTC) of the first hourly value
    wind_mph: tuple[float, ...]
    gust_mph: tuple[float, ...]
    rain_in_hr: tuple[float, ...]
    snow_in_hr: tuple[float, ...]
    timezone: str

    @property
    def end(self) -> int:
        return self.start + (len(self.wind_mph) - 1) * 3600

    def at(self, unix_s: float) -> dict | None:
        """Weather for a moment in time, or None if outside the forecast horizon.

        Wind is an instantaneous value at each hour, so the nearest hour is
        used. Rain and snow are totals for the hour *ending* at each
        timestamp, so the hour that contains the moment is used (ceil).
        """
        offset_h = (unix_s - self.start) / 3600
        wind_i = round(offset_h)
        precip_i = math.ceil(offset_h - 1e-9)
        n = len(self.wind_mph)
        if not (0 <= wind_i < n and 0 <= precip_i < n):
            return None
        return {
            "wind_mph": _num(self.wind_mph[wind_i]),
            "gust_mph": _num(self.gust_mph[wind_i]),
            "rain_in_hr": _num(self.rain_in_hr[precip_i]),
            "snow_in_hr": _num(self.snow_in_hr[precip_i]),
        }


def _num(v) -> float:
    return 0.0 if v is None else float(v)


def round_point(p: LatLon) -> LatLon:
    return (round(round(p[0] / ROUND_DEG) * ROUND_DEG, 4), round(round(p[1] / ROUND_DEG) * ROUND_DEG, 4))


def _cache_key(p: LatLon) -> str:
    return f"wx:v1:{p[0]:.4f}:{p[1]:.4f}"


def _parse(item: dict) -> Forecast:
    h = item["hourly"]
    rain = [(_num(r) + _num(s)) for r, s in zip(h["rain"], h["showers"])]
    return Forecast(
        start=int(h["time"][0]),
        wind_mph=tuple(_num(v) for v in h["wind_speed_10m"]),
        gust_mph=tuple(_num(v) for v in h["wind_gusts_10m"]),
        rain_in_hr=tuple(rain),
        snow_in_hr=tuple(_num(v) for v in h["snowfall"]),
        timezone=item.get("timezone") or "UTC",
    )


def _fetch_batch(points: list[LatLon]) -> list[Forecast]:
    data = get_json(
        settings.OPEN_METEO_URL,
        {
            "latitude": ",".join(f"{p[0]:.4f}" for p in points),
            "longitude": ",".join(f"{p[1]:.4f}" for p in points),
            "hourly": HOURLY_VARS,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timeformat": "unixtime",  # timestamps are always UTC with unixtime
            "timezone": "auto",  # gives us each location's IANA time zone for free
            "forecast_days": settings.FORECAST_DAYS,
            **({"apikey": settings.OPEN_METEO_API_KEY} if settings.OPEN_METEO_API_KEY else {}),
        },
        "Weather service (Open-Meteo)",
        timeout=40,
    )
    items = data if isinstance(data, list) else [data]
    if len(items) != len(points):
        raise UpstreamError("Weather service returned an unexpected number of locations.")
    return [_parse(i) for i in items]


def get_forecasts(points: list[LatLon]) -> list[Forecast]:
    """Forecast for each point (same order). Rounded duplicates share one lookup."""
    rounded = [round_point(p) for p in points]
    unique = list(dict.fromkeys(rounded))
    keys = {p: _cache_key(p) for p in unique}
    hits = cache.get_many(list(keys.values()))
    found: dict[LatLon, Forecast] = {p: hits[k] for p, k in keys.items() if k in hits}
    missing = [p for p in unique if p not in found]

    if missing:
        batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
        with ThreadPoolExecutor(max_workers=min(4, len(batches))) as pool:
            results = list(pool.map(_fetch_batch, batches))
        fresh: dict[str, Forecast] = {}
        for batch, forecasts in zip(batches, results):
            for p, f in zip(batch, forecasts):
                found[p] = f
                fresh[keys[p]] = f
        cache.set_many(fresh, settings.WEATHER_CACHE_SECONDS)

    return [found[p] for p in rounded]
