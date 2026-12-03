import pytest

from routing.risk import (
    RiskLevel,
    apply_load_rules,
    assess,
    assess_level,
    classify_rain,
    classify_snow,
    classify_wind,
)

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


@pytest.mark.parametrize(
    ("mph", "level"),
    [
        (0, L),
        (24.9, L),
        (25, M),
        (34, M),
        (34.9, M),
        (35, H),
        (44.9, H),
        (45, S),
        (54.9, S),
        (55, N),
        (80, N),
    ],
)
def test_wind_bands(mph, level):
    assert classify_wind(mph) == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0, L),
        (0.099, L),
        (0.10, M),
        (0.25, M),  # upper edge inclusive ("> 1.00" is No Travel, so 1.00 is Severe)
        (0.251, H),
        (0.50, H),
        (0.501, S),
        (1.00, S),
        (1.001, N),
        (3, N),
    ],
)
def test_rain_bands(inches, level):
    assert classify_rain(inches) == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0, L),
        (0.49, L),
        (0.5, M),
        (1.0, M),
        (1.01, H),
        (2.0, H),
        (2.01, S),
        (3.0, S),
        (3.01, N),
    ],
)
def test_snow_bands(inches, level):
    assert classify_snow(inches) == level


class TestLoadRules:
    def test_55_mph_is_no_travel_for_any_load(self):
        assert assess(55, 0, 0, load_lb=0).level == N
        assert assess(55, 0, 0, load_lb=80_000).level == N

    @pytest.mark.parametrize(("load", "level"), [(30_000, S), (30_001, N), (45_000, N)])
    def test_45_to_54_mph_threshold_is_strictly_over_30000(self, load, level):
        assert assess(45, 0, 0, load).level == level
        assert assess(54.9, 0, 0, load).level == level

    @pytest.mark.parametrize(("load", "level"), [(40_000, H), (40_001, S)])
    def test_35_to_44_mph_threshold_is_strictly_over_40000(self, load, level):
        assert assess(35, 0, 0, load).level == level
        assert assess(44.9, 0, 0, load).level == level

    def test_heavy_load_does_not_change_lower_wind_bands(self):
        assert assess(34.9, 0, 0, 80_000).level == M
        assert assess(10, 0, 0, 80_000).level == L

    def test_35_to_44_with_load_between_30k_and_40k_stays_high(self):
        # The 30,000 lb rule only applies at 45-54 mph.
        assert assess(40, 0, 0, 35_000).level == H

    def test_rule_text_is_reported(self):
        level, rule = apply_load_rules(S, 50, 38_000)
        assert level == N
        assert "30,000" in rule
        level, rule = apply_load_rules(H, 40, 42_000)
        assert level == S
        assert "40,000" in rule
        assert apply_load_rules(H, 40, 20_000) == (H, None)


class TestWorstOf:
    def test_worst_hazard_wins(self):
        r = assess(wind_mph=26, rain_in_hr=0.3, snow_in_hr=0.0, load_lb=10_000)
        assert (r.wind_level, r.rain_level, r.level) == (M, H, H)

    def test_snow_can_be_the_worst(self):
        assert assess(5, 0, 2.5, 0).level == S

    def test_load_rule_applies_before_taking_the_worst(self):
        # Wind 40 mph is High; with 41,000 lb it becomes Severe and beats High rain.
        r = assess(40, 0.4, 0, 41_000)
        assert r.level == S
        assert r.load_rule is not None
        assert any("Load rule" in x for x in r.reasons)

    def test_low_has_no_reasons(self):
        assert assess(5, 0, 0, 0).reasons == []

    def test_fast_path_matches_full_assessment(self):
        for wind in (0, 25, 35, 40, 45, 50, 55):
            for rain in (0, 0.1, 0.3, 0.6, 1.2):
                for snow in (0, 0.6, 1.5, 2.5, 3.5):
                    for load in (0, 35_000, 45_000):
                        assert assess_level(wind, rain, snow, load) == int(assess(wind, rain, snow, load).level)
