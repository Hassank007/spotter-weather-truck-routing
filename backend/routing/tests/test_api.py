"""End-to-end API tests with the third-party services stubbed out."""

import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from rest_framework.test import APIClient

from routing.services import osrm, weather
from routing.services.osrm import RawRoute
from routing.services.weather import Forecast

ORIGIN = (32.78, -96.80)
DEST = (39.74, -104.99)


def line(points, n=200):
    coords = []
    for (a_lat, a_lon), (b_lat, b_lon) in zip(points, points[1:]):
        for i in range(n):
            f = i / n
            coords.append((a_lat + (b_lat - a_lat) * f, a_lon + (b_lon - a_lon) * f))
    coords.append(points[-1])
    return coords


def raw(points, summary):
    coords = line(points)
    return RawRoute(coords, None, None, 0, 15 * 3600, summary, "osrm")


def fake_routes(origin, dest):
    # Fastest goes straight through the "storm"; the others go around it.
    return [
        raw([ORIGIN, (36.0, -101.0), DEST], "Direct"),
        raw([ORIGIN, (34.0, -104.0), DEST], "West"),
        raw([ORIGIN, (38.5, -97.5), DEST], "North-east"),
    ]


def fake_forecasts(points):
    start = (int(time.time()) // 3600 - 24) * 3600
    out = []
    for lat, lon in points:
        # A 45 mph wind storm around (36, -101): Severe, or No Travel above 30,000 lb.
        storm = abs(lat - 36.0) < 1.0 and abs(lon + 101.0) < 1.0
        n = 24 * 8
        out.append(
            Forecast(
                start=start,
                wind_mph=(46.0 if storm else 8.0,) * n,
                gust_mph=(60.0 if storm else 12.0,) * n,
                rain_in_hr=(0.0,) * n,
                snow_in_hr=(0.0,) * n,
                timezone="America/Chicago",
            )
        )
    return out


@pytest.fixture
def stubbed(monkeypatch):
    monkeypatch.setattr(osrm, "get_routes", fake_routes)
    monkeypatch.setattr(weather, "get_forecasts", fake_forecasts)


def payload(**overrides):
    tomorrow = datetime.now(ZoneInfo("America/Chicago")) + timedelta(days=1)
    body = {
        "origin": {"label": "Dallas, Texas", "lat": ORIGIN[0], "lon": ORIGIN[1]},
        "destination": {"label": "Denver, Colorado", "lat": DEST[0], "lon": DEST[1]},
        "departure": tomorrow.strftime("%Y-%m-%dT08:00"),
        "load_lb": 38_000,
        "interval_mi": 25,
    }
    body.update(overrides)
    return body


def test_plan_recommends_the_route_that_avoids_the_storm(stubbed):
    resp = APIClient().post("/api/plan/", payload(), format="json")
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert len(data["routes"]) == 3
    assert data["timezone"] == "America/Chicago"
    by_id = {r["id"]: r for r in data["routes"]}
    direct = next(r for r in data["routes"] if r["via"] == "Direct")
    # 46 mph + 38,000 lb -> No Travel via the load rule.
    assert direct["stats"]["miles_by_level"]["no_travel"] > 0
    assert any(cp["load_rule"] for cp in direct["checkpoints"] if cp.get("load_rule"))
    assert by_id[data["recommended_id"]]["via"] != "Direct"
    assert by_id[data["recommended_id"]]["rank"] == 1
    # Checkpoints are 25 miles apart and ETAs increase.
    cps = direct["checkpoints"]
    assert cps[1]["mile"] == pytest.approx(25, abs=0.1)
    assert [c["eta"] for c in cps] == sorted(c["eta"] for c in cps)
    assert sum(c["represents_mi"] for c in cps) == pytest.approx(direct["distance_mi"], abs=0.5)
    # Heatmap: 49 frames per layer, one char per grid cell.
    hm = data["heatmap"]
    assert len(hm["layers"]["risk"]) == 49
    assert all(len(frame) == hm["rows"] * hm["cols"] for frame in hm["layers"]["risk"])
    assert "4" in hm["layers"]["risk"][0]  # storm visible
    assert len(direct["positions"]) == 49


def test_light_load_turns_no_travel_into_severe(stubbed):
    data = APIClient().post("/api/plan/", payload(load_lb=20_000), format="json").json()
    direct = next(r for r in data["routes"] if r["via"] == "Direct")
    assert direct["stats"]["miles_by_level"]["no_travel"] == 0
    assert direct["stats"]["miles_by_level"]["severe"] > 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"interval_mi": 30},
        {"load_lb": -1},
        {"load_lb": 90_000},
        {"departure": "2020-01-01T08:00"},
        {"departure": "not a date"},
        {"origin": {"label": "x", "lat": 120, "lon": 0}},
    ],
)
def test_validation_errors(stubbed, overrides):
    resp = APIClient().post("/api/plan/", payload(**overrides), format="json")
    assert resp.status_code == 400


def test_same_origin_and_destination(stubbed):
    resp = APIClient().post(
        "/api/plan/", payload(destination={"label": "Dallas", "lat": 32.78, "lon": -96.80}), format="json"
    )
    assert resp.status_code == 400
    assert "same place" in resp.json()["detail"]


def test_short_query_geocode_returns_nothing_without_calling_upstream():
    resp = APIClient().get("/api/geocode/", {"q": "da"})
    assert resp.json() == {"results": []}


def test_heatmap_quota_error_still_returns_routes(monkeypatch):
    from routing.services.http import UpstreamError

    calls = {"n": 0}

    def flaky(points):
        calls["n"] += 1
        if calls["n"] == 2:  # second lookup = heatmap cells
            raise UpstreamError("Weather service (Open-Meteo) usage limit reached. Please try again in a minute.")
        return fake_forecasts(points)

    monkeypatch.setattr(osrm, "get_routes", fake_routes)
    monkeypatch.setattr(weather, "get_forecasts", flaky)
    resp = APIClient().post("/api/plan/", payload(), format="json")
    assert resp.status_code == 200
    data = resp.json()
    assert data["heatmap"] is None
    assert any("Heatmap unavailable" in w for w in data["warnings"])
    assert len(data["routes"]) == 3


def test_upstream_failure_is_a_502(monkeypatch):
    from routing.services.http import UpstreamError

    def down(origin, dest):
        raise UpstreamError("Routing service (OSRM) is not reachable right now. Please try again.")

    monkeypatch.setattr(osrm, "get_routes", down)
    resp = APIClient().post("/api/plan/", payload(), format="json")
    assert resp.status_code == 502
    assert "OSRM" in resp.json()["detail"]
