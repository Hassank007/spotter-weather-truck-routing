import pytest

from routing.services.weather import Forecast, _parse, round_point


def make(n=5, start=1_800_000_000):
    return Forecast(
        start=start,
        wind_mph=tuple(float(i) for i in range(n)),  # wind = hour index
        gust_mph=tuple(float(i) for i in range(n)),
        rain_in_hr=tuple(i / 10 for i in range(n)),  # rain = hour index / 10
        snow_in_hr=(0.0,) * n,
        timezone="UTC",
    )


def test_exact_hour():
    f = make()
    wx = f.at(f.start + 2 * 3600)
    assert wx["wind_mph"] == 2 and wx["rain_in_hr"] == 0.2


def test_between_hours_wind_nearest_precip_hour_ending_after():
    f = make()
    wx = f.at(f.start + 2 * 3600 + 20 * 60)  # 02:20
    assert wx["wind_mph"] == 2  # nearest hour (02:00)
    assert wx["rain_in_hr"] == 0.3  # total for 02:00-03:00, stamped 03:00
    wx = f.at(f.start + 2 * 3600 + 40 * 60)  # 02:40
    assert wx["wind_mph"] == 3


def test_outside_horizon_is_none():
    f = make()
    assert f.at(f.start - 3600) is None
    assert f.at(f.end + 3600) is None
    assert f.at(f.end) is not None


def test_parse_adds_showers_to_rain_and_handles_nulls():
    item = {
        "timezone": "America/Chicago",
        "hourly": {
            "time": [100, 3700],
            "wind_speed_10m": [10, None],
            "wind_gusts_10m": [20, 25],
            "rain": [0.05, None],
            "showers": [0.07, 0.01],
            "snowfall": [0, 0.3],
        },
    }
    f = _parse(item)
    assert f.rain_in_hr == pytest.approx((0.12, 0.01))
    assert f.wind_mph == (10.0, 0.0)
    assert f.timezone == "America/Chicago"


def test_round_point_groups_nearby_locations():
    assert round_point((32.7767, -96.797)) == round_point((32.7601, -96.8301))
    assert round_point((32.7767, -96.797)) == (32.8, -96.8)
