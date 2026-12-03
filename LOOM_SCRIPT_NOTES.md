# Loom walkthrough: talking points (5-10 min)

Not a script. Glance at these and say it in your own words. Rough timings in brackets.

## Before you press record
- Open the live Render URL a minute early (free instances sleep; the first load takes ~1 min).
- Run one plan first so the weather cache is warm and the demo is instant.
- Pick a trip with visible weather today (check a few; Dallas → Atlanta had a storm on 3 Dec).
- Have open in tabs: the app, the GitHub repo (green CI tick), VS Code on `risk.py` / `ranking.py`, a terminal for `pytest`.
- Browser zoom ~110 %, close notifications, hide bookmarks bar. Aim for 7-8 min.

## 1. The problem and the result (1 min)
- A driver wants the safest of 3 routes, judged on the weather *when the truck gets there*, not the weather now.
- Show the live app. Before recording, find a trip with real weather: run Dallas → Denver and Dallas → Atlanta
  (or any trip where the heatmap shows colour). The weather changes daily.
- Inputs: origin and destination (autocomplete), departure in the origin's local time, load weight, interval.

## 2. Demo the main flow (2-3 min)
- Submit. Point out: 3 route cards ranked best first, the Recommended badge, and the "Why this route" line.
- On the map: the selected route is coloured by risk, the others are dashed grey (click one to switch).
- Open a checkpoint popup: ETA, wind and gust, rain, snow, level, and the load rule if one fired.
- Change the load (for example 25,000 → 42,000 lb) on a windy trip and show a level move up from the load rule.
- Switch the interval 10 / 25 / 50 and show the checkpoint count change.
- Heatmap: drag the slider, press Play, switch layers (risk, wind, rain, snow). The truck marker shows where the
  truck is at that hour. Point out it is instant: all 49 hours come down in one response.
- The checkpoint table: same data as the map, for keyboard and screen-reader users. "Mile" links fly to the marker.

## 3. The logic (2-3 min), which is 40% of the score
- Open `backend/routing/risk.py`: the thresholds as data, the band-edge decisions (34.9 Moderate / 35 High;
  0.25 rain Moderate / 0.2501 High), the load rules raise the wind level before taking the worst of the three.
- `geometry.py`: checkpoints every N miles along the real polyline, ETA from OSRM's per-segment durations
  (so slow city miles count as slow), with a 65 mph truck cap.
- Forecast hour: wind uses the nearest hour, rain and snow use the hour that contains the ETA (they are hourly totals).
- `ranking.py`: each checkpoint stands for half the gap to each neighbour, so miles add up exactly. The key is
  No Travel miles, Severe, High, average, time. Explain why No Travel goes first (otherwise 50 No Travel miles
  would beat 1 Severe mile).
- OSRM often returns only 2 routes, so explain the via-point third route and the spur removal. Be upfront that
  it is generated and that OSRM is a car profile.
- Show the tests running (`pytest`, 92 tests), with the boundary tests on screen.

## 4. UI and performance (1-2 min), the other 40%
- One API call per plan, then everything else is client-side state.
- Weather batched (100 locations per request, in parallel) and cached per ~11 km cell for 30 min; the second run of
  the same trip is about 0.3 s on the server.
- Heatmap: a compact string per hour becomes a tiny PNG that the map stretches. No point summing like leaflet.heat,
  so the colour is exactly the level. Mercator-spaced rows so it lines up.
- Canvas renderer for markers, memoised layers, vendor chunks split.
- Quota handling: if the weather API's quota runs out on the heatmap, routes still come back with a note.

## 5. Code quality and trade-offs (1 min)
- Pure functions (risk, geometry, ranking, heatmap) vs. services with I/O; `planner.py` is the only place they meet.
- Settings from env vars, Docker + Render blueprint, CI on every push (ruff, pytest, oxlint, vitest, build).
- Accessibility: you are a Section 508 Trusted Tester. Mention text plus colour, labelled controls, focus handling,
  live region, the table alternative to the map. axe-core (WCAG 2.2 AA + best practice) reports 0 violations on the
  empty form, the results, the checkpoint table, a map popup and at 375 px mobile width.
- What you would do next: a truck-specific router (height/weight limits, e.g. a commercial API), hours-of-service
  breaks in the ETA, a "best departure time" search across the 48 h window, Redis in production.
- Say plainly that you built it with Claude Code: you designed the approach and reviewed and tested every change.
