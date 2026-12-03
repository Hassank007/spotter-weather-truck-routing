"""Place search (autocomplete) via Photon, an OpenStreetMap geocoder that needs no key."""

from __future__ import annotations

import hashlib

from django.conf import settings
from django.core.cache import cache

from .http import get_json

# North America: OSRM public data and the mph / lb rules make this a US-centric tool.
BBOX = "-170,14,-50,72"


def _label(props: dict) -> str:
    parts = []
    street = " ".join(x for x in (props.get("housenumber"), props.get("street")) if x)
    name = props.get("name")
    if name:
        parts.append(name)
    if street and street != name:
        parts.append(street)
    is_settlement = props.get("osm_key") == "place"
    # A town's own name is already in ``name``; only add the county for addresses and POIs outside a city.
    locality = props.get("city") or (None if is_settlement else props.get("county"))
    for v in (locality, props.get("state")):
        if v and v not in parts:
            parts.append(v)
    country = props.get("countrycode")
    if country and country.upper() != "US":
        parts.append(country.upper())
    return ", ".join(parts)


def search(query: str, limit: int = 6) -> list[dict]:
    query = " ".join(query.split())[:120]
    key = "geo:v1:" + hashlib.sha1(query.lower().encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = get_json(
        settings.PHOTON_URL,
        {"q": query, "limit": limit, "lang": "en", "bbox": BBOX},
        "Place search (Photon)",
        timeout=10,
    )
    results = []
    seen = set()
    for f in data.get("features", []):
        lon, lat = f["geometry"]["coordinates"]
        label = _label(f.get("properties", {}))
        if not label or label in seen:
            continue
        seen.add(label)
        results.append({"label": label, "lat": round(lat, 6), "lon": round(lon, 6)})
    cache.set(key, results, 60 * 60 * 24)
    return results
