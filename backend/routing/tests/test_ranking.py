import pytest

from routing.geometry import METERS_PER_MILE as MILE
from routing.ranking import deciding_criterion, explain, rank, summarize
from routing.risk import RiskLevel

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


def route(levels, miles_each=10.0, hours=10.0):
    lengths = [miles_each * MILE] * len(levels)
    return summarize(levels, lengths, sum(lengths), hours * 3600)


class TestMileAccounting:
    def test_miles_per_level(self):
        s = route([L, H, H, S])
        assert s.miles_by_level[L] == pytest.approx(10)
        assert s.high_miles == pytest.approx(20)
        assert s.severe_miles == pytest.approx(10)
        assert s.no_travel_miles == 0

    def test_average_is_mile_weighted(self):
        s = summarize([L, S], [30 * MILE, 10 * MILE], 40 * MILE, 3600)
        assert s.average_risk == pytest.approx((0 * 30 + 3 * 10) / 40)

    def test_unknown_miles_are_excluded_from_average(self):
        s = summarize([H, None], [10 * MILE, 10 * MILE], 20 * MILE, 3600)
        assert s.unknown_miles == pytest.approx(10)
        assert s.average_risk == pytest.approx(2)
        assert s.worst_level == H

    def test_length_mismatch_is_an_error(self):
        with pytest.raises(ValueError):
            summarize([L], [], 0, 0)


class TestRankingOrder:
    def test_fewest_severe_miles_beats_everything_else(self):
        safer_but_slow = route([L, L, H, H, H, H], hours=20)
        one_severe_fast = route([L, L, L, L, L, S], hours=5)
        assert rank([one_severe_fast, safer_but_slow]) == [1, 0]
        assert deciding_criterion(safer_but_slow, one_severe_fast) == "severe_miles"

    def test_high_miles_break_a_severe_tie(self):
        a = route([S, H, H, L], hours=5)
        b = route([S, H, L, L], hours=9)
        assert rank([a, b]) == [1, 0]
        assert deciding_criterion(b, a) == "high_miles"

    def test_average_risk_breaks_a_severe_and_high_tie(self):
        a = route([H, M, M, L], hours=5)
        b = route([H, M, L, L], hours=9)
        assert rank([a, b]) == [1, 0]
        assert deciding_criterion(b, a) == "average_risk"

    def test_travel_time_breaks_a_full_weather_tie(self):
        a = route([L, M], hours=9)
        b = route([M, L], hours=8)
        assert rank([a, b]) == [1, 0]
        assert deciding_criterion(b, a) == "duration"

    def test_no_travel_ranks_worse_than_severe(self):
        # Without the No Travel rule, this route would win on "0 Severe miles".
        blocked = route([L, N, L, L], hours=5)
        severe = route([L, S, S, L], hours=9)
        assert rank([blocked, severe]) == [1, 0]
        assert deciding_criterion(severe, blocked) == "no_travel_miles"

    def test_float_noise_does_not_decide(self):
        a = summarize([S], [10.00001 * MILE], 1, 7200)
        b = summarize([S], [10.0 * MILE], 1, 3600)
        assert rank([a, b]) == [1, 0]  # same Severe miles after rounding -> faster wins

    def test_three_routes(self):
        a = route([L, H, L], hours=6)
        b = route([L, L, L], hours=7)
        c = route([S, L, L], hours=4)
        assert rank([a, b, c]) == [1, 0, 2]


def test_explanations_are_specific():
    best = route([L, L, H], hours=8)
    worse = route([L, S, S], hours=6)
    assert explain(best, worse, "Route A", "Route B") == "Route A has 0 Severe miles vs 20 on Route B"
    tie = route([L, L, H], hours=9)
    assert (
        explain(best, tie, "Route A", "Route C")
        == "Route A has the same weather risk as Route C and is 1 h 0 min faster"
    )


def test_explanation_shows_decimals_when_they_decide():
    a = summarize([S], [0.4 * MILE], 1, 3600)
    b = summarize([S], [0.3 * MILE], 1, 3600)
    assert explain(b, a, "B", "A") == "B has 0.3 Severe miles vs 0.4 on A"
