"""Weather risk classification for a single checkpoint.

Pure functions only: no I/O, no Django. Every threshold from the brief lives
here so it can be read, reviewed and unit-tested in one place.

Boundary interpretation (documented in the README):

* Wind bands are written as whole-mph ranges (<25, 25-34, 35-44, 45-54, >=55).
  Forecast wind has decimals, so the bands are treated as half-open intervals:
  [25, 35) Moderate, [35, 45) High, [45, 55) Severe, >=55 No Travel.
  34.9 mph is therefore Moderate and 35.0 mph is High.
* Rain and snow bands end with "> X" for No Travel, so each band's upper edge
  is inclusive: rain 0.25 in/hr is Moderate, 0.2501 is High, 1.00 is Severe,
  1.0001 is No Travel. Only the Low band is open (< 0.10 / < 0.5).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class RiskLevel(IntEnum):
    """Ordered risk levels. The integer value is the score used for averages."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def key(self) -> str:
        return self.name.lower()


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}

# Lower edges of Moderate, High, Severe, No Travel. Wind edges are inclusive
# lower bounds (value >= edge moves up a level).
WIND_EDGES_MPH = (25.0, 35.0, 45.0, 55.0)
# Upper edges of Low (exclusive), Moderate, High, Severe (inclusive).
# value < edge[0] is Low; value <= edge[i] (i >= 1) is level i; above the last
# edge is No Travel.
RAIN_EDGES_IN_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_EDGES_IN_HR = (0.5, 1.0, 2.0, 3.0)

# Load rules (pounds).
NO_TRAVEL_LOAD_LB_AT_45_MPH = 30_000  # 45-54 mph and load > 30,000 lb -> No Travel
SEVERE_LOAD_LB_AT_35_MPH = 40_000  # 35-44 mph and load > 40,000 lb -> Severe


def classify_wind(wind_mph: float) -> RiskLevel:
    level = RiskLevel.LOW
    for i, edge in enumerate(WIND_EDGES_MPH, start=1):
        if wind_mph >= edge:
            level = RiskLevel(i)
    return level


def _classify_precip(value: float, edges: tuple[float, float, float, float]) -> RiskLevel:
    if value < edges[0]:
        return RiskLevel.LOW
    for i, edge in enumerate(edges[1:], start=1):
        if value <= edge:
            return RiskLevel(i)
    return RiskLevel.NO_TRAVEL


def classify_rain(rain_in_hr: float) -> RiskLevel:
    return _classify_precip(rain_in_hr, RAIN_EDGES_IN_HR)


def classify_snow(snow_in_hr: float) -> RiskLevel:
    return _classify_precip(snow_in_hr, SNOW_EDGES_IN_HR)


def apply_load_rules(wind_level: RiskLevel, wind_mph: float, load_lb: float) -> tuple[RiskLevel, str | None]:
    """Raise the wind level for heavy loads. Returns (level, rule description or None).

    Rules from the brief:
      * >= 55 mph -> No Travel for any load (already the base wind level).
      * 45-54 mph and load > 30,000 lb -> No Travel.
      * 35-44 mph and load > 40,000 lb -> Severe.
    A load rule never lowers a level.
    """
    if wind_level == RiskLevel.SEVERE and load_lb > NO_TRAVEL_LOAD_LB_AT_45_MPH:
        return RiskLevel.NO_TRAVEL, (
            f"Load rule: wind 45-54 mph with load over {NO_TRAVEL_LOAD_LB_AT_45_MPH:,} lb is No Travel"
        )
    if wind_level == RiskLevel.HIGH and load_lb > SEVERE_LOAD_LB_AT_35_MPH:
        return RiskLevel.SEVERE, (f"Load rule: wind 35-44 mph with load over {SEVERE_LOAD_LB_AT_35_MPH:,} lb is Severe")
    return wind_level, None


@dataclass(frozen=True)
class CheckpointRisk:
    level: RiskLevel
    wind_level: RiskLevel
    rain_level: RiskLevel
    snow_level: RiskLevel
    load_rule: str | None
    reasons: list[str] = field(default_factory=list)


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> CheckpointRisk:
    """Checkpoint level = worst of wind (after load rules), rain and snow."""
    base_wind = classify_wind(wind_mph)
    wind_level, load_rule = apply_load_rules(base_wind, wind_mph, load_lb)
    rain_level = classify_rain(rain_in_hr)
    snow_level = classify_snow(snow_in_hr)
    level = max(wind_level, rain_level, snow_level)

    reasons: list[str] = []
    if level > RiskLevel.LOW:
        if wind_level == level:
            reasons.append(f"Wind {wind_mph:.0f} mph ({wind_level.label})")
        if rain_level == level:
            reasons.append(f"Rain {rain_in_hr:.2f} in/hr ({rain_level.label})")
        if snow_level == level:
            reasons.append(f"Snow {snow_in_hr:.2f} in/hr ({snow_level.label})")
        if load_rule and wind_level == level:
            reasons.append(load_rule)
    return CheckpointRisk(level, wind_level, rain_level, snow_level, load_rule, reasons)


def assess_level(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> int:
    """Fast path used by the heatmap (thousands of cells x 49 hours): level only."""
    wind_level, _ = apply_load_rules(classify_wind(wind_mph), wind_mph, load_lb)
    return int(max(wind_level, classify_rain(rain_in_hr), classify_snow(snow_in_hr)))
