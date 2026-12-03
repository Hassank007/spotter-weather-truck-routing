"""Route summaries and the recommendation.

Preference order from the brief:
  1. fewest Severe miles, 2. fewest High miles, 3. lowest average risk,
  4. shortest travel time.

Assumption (documented in the README): No Travel is worse than Severe, so
"fewest No Travel miles" is checked before step 1. Without this a route with
50 No Travel miles and 0 Severe miles would beat a route with 1 Severe mile.
"""

from __future__ import annotations

from dataclasses import dataclass

from .geometry import METERS_PER_MILE
from .risk import RiskLevel

# Rounding applied before comparing, so float noise (e.g. 12.000001 vs 12.0
# miles) never decides a recommendation.
MILES_PRECISION = 1
AVG_PRECISION = 2


@dataclass(frozen=True)
class RouteSummary:
    distance_m: float
    duration_s: float
    miles_by_level: dict[RiskLevel, float]
    unknown_miles: float
    average_risk: float | None  # mile-weighted mean of level scores (Low 0 .. No Travel 4)
    worst_level: RiskLevel | None

    @property
    def no_travel_miles(self) -> float:
        return self.miles_by_level[RiskLevel.NO_TRAVEL]

    @property
    def severe_miles(self) -> float:
        return self.miles_by_level[RiskLevel.SEVERE]

    @property
    def high_miles(self) -> float:
        return self.miles_by_level[RiskLevel.HIGH]


def summarize(
    levels: list[RiskLevel | None], lengths_m: list[float], distance_m: float, duration_s: float
) -> RouteSummary:
    """Mile accounting: each checkpoint's level applies to the miles it represents.

    ``None`` levels (no forecast for that ETA) are counted as unknown miles and
    left out of the average.
    """
    if len(levels) != len(lengths_m):
        raise ValueError("levels and lengths must be the same length")
    miles = {level: 0.0 for level in RiskLevel}
    unknown = 0.0
    weighted = 0.0
    known = 0.0
    for level, length in zip(levels, lengths_m):
        mi = length / METERS_PER_MILE
        if level is None:
            unknown += mi
            continue
        miles[level] += mi
        weighted += int(level) * mi
        known += mi
    known_levels = [lv for lv in levels if lv is not None]
    return RouteSummary(
        distance_m=distance_m,
        duration_s=duration_s,
        miles_by_level=miles,
        unknown_miles=unknown,
        average_risk=(weighted / known) if known > 0 else None,
        worst_level=max(known_levels) if known_levels else None,
    )


def ranking_key(s: RouteSummary) -> tuple:
    avg = s.average_risk if s.average_risk is not None else float(RiskLevel.NO_TRAVEL)
    return (
        round(s.no_travel_miles, MILES_PRECISION),
        round(s.severe_miles, MILES_PRECISION),
        round(s.high_miles, MILES_PRECISION),
        round(avg, AVG_PRECISION),
        round(s.duration_s),
    )


def rank(summaries: list[RouteSummary]) -> list[int]:
    """Indices of ``summaries`` from best to worst. Stable for full ties."""
    return sorted(range(len(summaries)), key=lambda i: ranking_key(summaries[i]))


CRITERIA = (
    ("no_travel_miles", "fewest No Travel miles"),
    ("severe_miles", "fewest Severe miles"),
    ("high_miles", "fewest High miles"),
    ("average_risk", "lowest average risk"),
    ("duration", "shortest travel time"),
)


def deciding_criterion(best: RouteSummary, other: RouteSummary) -> str | None:
    """Name of the first criterion where ``best`` beats ``other`` (None if fully tied)."""
    kb, ko = ranking_key(best), ranking_key(other)
    for (name, _), vb, vo in zip(CRITERIA, kb, ko):
        if vb < vo:
            return name
        if vb > vo:  # should not happen when best is ranked first
            return None
    return None


def _fmt_duration(seconds: float) -> str:
    minutes = round(abs(seconds) / 60)
    h, m = divmod(minutes, 60)
    return f"{h} h {m} min" if h else f"{m} min"


def _mi(miles: float) -> str:
    """Whole miles, or one decimal when that is what separates two routes (e.g. 0.4 vs 0)."""
    r = round(miles, MILES_PRECISION)
    return f"{r:.0f}" if r == round(r) else f"{r:.1f}"


def explain(best: RouteSummary, other: RouteSummary, best_name: str, other_name: str) -> str:
    """One plain-English sentence: why ``best`` is preferred over ``other``."""
    criterion = deciding_criterion(best, other)
    b, o = best_name, other_name
    if criterion == "no_travel_miles":
        return f"{b} has {_mi(best.no_travel_miles)} No Travel miles vs {_mi(other.no_travel_miles)} on {o}"
    if criterion == "severe_miles":
        return f"{b} has {_mi(best.severe_miles)} Severe miles vs {_mi(other.severe_miles)} on {o}"
    if criterion == "high_miles":
        return (
            f"{b} and {o} have the same Severe miles; {b} has {_mi(best.high_miles)} High miles "
            f"vs {_mi(other.high_miles)}"
        )
    if criterion == "average_risk":
        return (
            f"{b} and {o} tie on Severe and High miles; {b}'s average risk is "
            f"{best.average_risk:.2f} vs {other.average_risk:.2f}"
        )
    if criterion == "duration":
        return f"{b} has the same weather risk as {o} and is {_fmt_duration(other.duration_s - best.duration_s)} faster"
    return f"{b} and {o} tie on every criterion"
