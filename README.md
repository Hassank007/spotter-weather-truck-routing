# Truck Weather Router

A React + Django app that helps a truck driver pick the safest route between two places, based on the
forecast at the time the truck will actually be at each point along the way, the load weight, and travel time.

**Live app:** _add the Render URL here after deploying_ · **Walkthrough:** _add the Loom link here_

![Dallas to Atlanta through a storm: three routes, risk-coloured checkpoints and the corridor heatmap](docs/screenshots/08-storm-trip.png)

## What it does

1. The driver enters origin, destination (autocomplete), departure time (local time at the origin), load weight
   and a checkpoint interval (10, 25 or 50 miles).
2. The backend gets **3 route options** from OSRM.
3. Along each route it places a checkpoint every N miles, works out the truck's **ETA** at each one, and reads the
   **forecast for that hour** at that place (wind, rain, snow).
4. Each checkpoint gets a risk level from the brief's thresholds and **load rules**.
5. Routes are ranked: fewest Severe miles, then fewest High miles, then lowest average risk, then shortest time.
   The recommended route explains in plain words why it beat each alternative.
6. The map shows all routes (the selected one coloured by risk), every checkpoint with a popup (ETA, wind/gust,
   rain, snow, level, the rule that caused it), a legend, and a **weather heatmap along the corridor with a 0-48 h
   slider** (play button, and layers for overall risk, wind, rain and snow). A truck marker shows where the truck
   is on the selected route at the chosen hour.
7. Every checkpoint is also listed in a table, which is the text alternative to the map.

| Calm trip (Dallas to Denver, 38,000 lb, every 25 mi) | Checkpoint details |
| --- | --- |
| ![](docs/screenshots/02-routes.png) | ![](docs/screenshots/05-checkpoint-popup.png) |
| **Heatmap at +12 h** | **Mobile** |
| ![](docs/screenshots/03-heatmap-12h.png) | ![](docs/screenshots/07-mobile.png) |

## Architecture

```
frontend/  React 19 + TypeScript (Vite), MUI, react-leaflet
   └─ npm run build ──► backend/frontend_build/  (served by Django + WhiteNoise under /static/)
backend/   Django 6 + Django REST Framework
   config/            settings (all deploy config from env vars), urls
   routing/
     risk.py          pure: thresholds, load rules, worst-of           ┐
     geometry.py      pure: distance/time along a polyline, checkpoints│ no I/O, fully unit-tested
     ranking.py       pure: mile accounting, ranking, explanations     │
     heatmap.py       pure: corridor grid (Web-Mercator rows)          ┘
     services/        OSRM, Open-Meteo, Photon clients (timeouts, retries, caching)
     planner.py       the only place that combines I/O with the pure logic
     views.py         POST /api/plan/, GET /api/geocode/, GET /api/health/
```

One request does all the work: `POST /api/plan/` returns routes, checkpoints, summaries, the recommendation and
the full 49-hour heatmap. After that the slider, layer switch, route selection and table are pure client-side
state, so nothing is refetched while the user explores.

### Performance and caching

- **Weather is batched**: every checkpoint of all 3 routes goes to Open-Meteo in batches of 100 locations
  (parallel requests), then the heatmap cells in a second pass.
- **Weather is cached per location** (rounded to 0.1°, about 11 km) for 30 minutes, with the full 8-day hourly
  series. Points that round to the same cell, on any route or any later trip, share one lookup. Routes are cached
  for 6 hours. The cache is Django's file cache (shared by all gunicorn workers); set `REDIS_URL` to use Redis.
- A repeated Dallas to Denver plan takes about **0.3 s** on the server; a cold one about 3-5 s, almost all of it
  waiting on the third-party APIs.
- **Heatmap frames are tiny**: the API sends each hour as a string with one character per grid cell (`.` outside
  the corridor, `0`-`4` level, `?` no data). The browser turns each frame into a PNG with one pixel per cell
  once per result, and the map stretches it over the corridor; the browser's smoothing blends cells into a
  heatmap. Moving the slider only swaps an image URL. Grid rows are spaced evenly in Web-Mercator Y, so cells
  line up exactly with the map.
- I chose this over `leaflet.heat`: that plugin adds up overlapping points, so a wide area of Low risk can look
  like High. Here a cell's colour is exactly its level.
- Responses are gzipped; Vite's hashed assets are served with far-future cache headers; vendor code (React,
  MUI, Leaflet) is split into its own chunks.
- The map uses Leaflet's canvas renderer for hundreds of checkpoint markers; route layers are memoised.

## How risk works

Per checkpoint, using the forecast hour that matches the truck's ETA there:

| Level | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
| --- | --- | --- | --- |
| Low | < 25 | < 0.10 | < 0.5 |
| Moderate | 25-34 | 0.10-0.25 | 0.5-1.0 |
| High | 35-44 | 0.25-0.50 | 1.0-2.0 |
| Severe | 45-54 | 0.50-1.00 | 2.0-3.0 |
| No Travel | ≥ 55 | > 1.00 | > 3.0 |

Load rules (applied to the wind level before taking the worst): ≥ 55 mph is No Travel for any load;
45-54 mph with a load over 30,000 lb is No Travel; 35-44 mph with a load over 40,000 lb is Severe.
**Checkpoint level = worst of wind (after load rules), rain and snow.**

**Band edges** (the brief's ranges overlap at the edges, so I had to choose; all are tested in
`routing/tests/test_risk.py`):

- Wind bands are whole-mph ranges, but forecasts have decimals, so they are half-open: 34.9 mph is Moderate,
  35.0 is High, 54.9 is Severe, 55.0 is No Travel.
- Rain and snow end with "> 1.00" / "> 3.0" for No Travel, so each band's upper edge is inclusive:
  0.25 in/hr rain is Moderate and 0.2501 is High; 1.00 is Severe and 1.001 is No Travel.
- "Over 30,000 lb" and "over 40,000 lb" are strict: exactly 30,000 lb at 50 mph stays Severe.

## How the recommendation works

1. **Mile accounting.** Each checkpoint stands for the stretch of road halfway to its neighbours (the origin and
   destination cover half an interval each), so the miles always add up to the route length. A route's
   "Severe miles" is the sum of the miles represented by its Severe checkpoints.
2. **Average risk** is the mile-weighted mean of the level scores (Low 0, Moderate 1, High 2, Severe 3,
   No Travel 4).
3. **Ranking**, best first, by this key:
   `(No Travel miles, Severe miles, High miles, average risk, drive time)`.
   Miles are compared at 0.1 mi and average risk at 0.01 so floating-point noise never decides a route.
4. **No Travel ranks before Severe.** The brief's order starts at Severe miles, which would let a route with
   50 No Travel miles and 0 Severe miles beat a route with 1 Severe mile. I treat No Travel as worse than Severe,
   rank it first, flag it on the route card, and warn if every route has some (suggesting a later departure).
5. The recommended card lists the deciding reason against each alternative, e.g.
   _"Route C has 0 No Travel miles vs 10 on Route A"_ or _"Route A has the same weather risk as Route B and is
   52 min faster"_.

## Assumptions and limitations

- **Routing** uses the public OSRM demo server, which has a **car** profile only (no truck height/weight
  restrictions). Truck ETAs are made more realistic by capping every road segment at **65 mph**
  (`TRUCK_MAX_SPEED_MPH`); OSRM's per-segment durations are used, so ETAs follow real road speeds.
- **Three routes**: OSRM often returns only 1-2 alternatives. When it does, the app routes through a via point
  pushed sideways (±15% then ±30% of the trip's straight-line length) from the fastest route's midpoint, keeps a
  candidate only if it is at most 60% longer and differs from the existing routes on at least 20% of its length,
  and cuts out any out-and-back spur at the via point. The card says when a route was generated this way.
- **ETAs** assume continuous driving from the departure time: no rest stops or hours-of-service breaks.
- **Departure time** is local time at the origin; the time zone comes from Open-Meteo for the origin point.
  All times on screen are in that time zone, with its abbreviation.
- **Weather** is Open-Meteo's best-match model (HRRR/GFS blend in the US). Wind risk uses **sustained** 10 m wind
  speed (gusts are shown but not scored). Rain = `rain + showers`; snow = `snowfall` depth; both are totals for
  the hour, so they are already in/hr. Wind is instantaneous, so the nearest hour to the ETA is used; rain and
  snow use the hour that contains the ETA.
- Checkpoints are snapped to a 0.1° weather grid (at most ~5.5 km away), close to the GFS model resolution.
- If an ETA falls outside the forecast, that checkpoint is "No forecast": its miles are reported as unknown and
  left out of the average. Departures are limited to the next 5 days so this does not normally happen.
- **Heatmap**: cells within 60 km of any route, at most 180 cells (cell size grows for long trips), for every hour
  from departure to +48 h. The slider is anchored to the departure hour.
- **Quotas**: Open-Meteo's free tier allows about 600 locations per minute and 10,000 per day. A plan uses about
  100-450 locations depending on distance and interval, and repeats come from the cache. If the quota runs out
  while loading the heatmap, the routes and recommendation are still returned and the heatmap is skipped with a
  message. `OPEN_METEO_API_KEY` switches to the paid endpoint.
- Place search uses Photon (OpenStreetMap), limited to North America because the rules are in mph and lb.

## APIs used (no keys needed)

| Purpose | API |
| --- | --- |
| Routing | [OSRM](https://project-osrm.org/) public server: `alternatives=3`, full GeoJSON geometry, per-segment distance/duration annotations |
| Weather | [Open-Meteo](https://open-meteo.com/) forecast: hourly `wind_speed_10m`, `wind_gusts_10m`, `rain`, `showers`, `snowfall` in mph and inches, many locations per request |
| Geocoding | [Photon](https://photon.komoot.io/) (OpenStreetMap data), called through the backend with a descriptive User-Agent and a 300 ms debounce |
| Map tiles | OpenStreetMap |

## Accessibility

Built to WCAG 2.2 AA: labelled form controls with inline errors and focus moved to the first invalid field;
risk levels always shown as text as well as colour; route cards use a real heading and toggle button
(`aria-pressed`); the slider announces "N hours after departure, <time>"; results are announced in a polite live
region and focus moves to the results heading; skip link; visible focus rings; and the checkpoint table gives the
same information as the map markers.

## Run locally

Requirements: Python 3.12+, Node 22.

```bash
# backend
python -m venv .venv
.venv/Scripts/activate        # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r backend/requirements-dev.txt
cd backend
DJANGO_DEBUG=1 python manage.py runserver        # PowerShell: $env:DJANGO_DEBUG=1; python manage.py runserver

# frontend (second terminal) - Vite proxies /api to Django on :8000
cd frontend
npm install
npm run dev                                       # http://localhost:5173
```

Single-server mode, like production: `cd frontend && npm run build`, then
`cd backend && python manage.py collectstatic --noinput && python manage.py runserver`; open http://localhost:8000.

### Tests and linting

```bash
cd backend && pytest && ruff check . && ruff format --check .   # 92 tests
cd frontend && npm test && npm run lint && npm run build
python scripts/screenshots.py http://127.0.0.1:8000             # headless end-to-end run + screenshots
```

The backend tests cover every threshold edge, each load rule, worst-of, mile accounting, each ranking step
(including No Travel before Severe and float-noise ties), ETA interpolation, the truck speed cap, via-point spur
removal, the corridor grid, forecast-hour selection, and the API end to end with the third-party services
stubbed (including validation errors, a 502 when routing is down, and the heatmap-quota fallback).
`.github/workflows/ci.yml` runs all of it in GitHub Actions on every push.

## Deploy (Render, free)

The repo has a `Dockerfile` (builds the React app, then a Python image running gunicorn) and a `render.yaml`
blueprint.

1. In Render: **New > Blueprint**, connect GitHub, pick this repository, **Apply**.
   (Or **New > Web Service**, pick the repo, Runtime **Docker**, Instance type **Free**, Health check path
   `/api/health/`, and add env var `DJANGO_SECRET_KEY` with any long random value.)
2. Wait for the first build (about 5 minutes). The app is served at `https://<service>.onrender.com`.
   `ALLOWED_HOSTS` picks up Render's hostname automatically.

Environment variables (all optional except the secret key): `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`,
`DJANGO_DEBUG`, `REDIS_URL`, `OPEN_METEO_API_KEY`, `TRUCK_MAX_SPEED_MPH`, `PLAN_RATE_LIMIT` (default 15/min per
IP), `GEOCODE_RATE_LIMIT`. Free Render instances sleep when idle, so the first request after a while takes
about a minute.

## How I built it

Built with Claude Code as my coding assistant; I designed the approach, reviewed and tested every change.
