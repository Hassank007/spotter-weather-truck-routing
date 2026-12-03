"""Shared HTTP session for third-party APIs (timeouts, User-Agent, one retry)."""

from __future__ import annotations

import logging

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


class UpstreamError(Exception):
    """A third-party API failed or returned something unusable. Message is user-safe."""


def _make_session() -> requests.Session:
    session = requests.Session()
    session.headers["User-Agent"] = settings.HTTP_USER_AGENT
    retry = Retry(total=2, backoff_factor=0.5, status_forcelist=(502, 503, 504), allowed_methods=("GET",))
    adapter = HTTPAdapter(max_retries=retry, pool_maxsize=8)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


session = _make_session()


def get_json(url: str, params: dict, service: str, timeout: float = 20.0):
    try:
        resp = session.get(url, params=params, timeout=timeout)
    except requests.RequestException as exc:
        logger.warning("%s request failed: %s", service, exc)
        raise UpstreamError(f"{service} is not reachable right now. Please try again.") from exc
    if resp.status_code == 429:
        try:
            reason = resp.json().get("reason", "")
        except ValueError:
            reason = ""
        logger.warning("%s rate limited: %s", service, reason)
        when = "tomorrow" if "daily" in reason.lower() else "in a minute"
        raise UpstreamError(f"{service} usage limit reached. Please try again {when}.")
    if resp.status_code >= 400:
        logger.warning("%s returned %s: %s", service, resp.status_code, resp.text[:300])
        raise UpstreamError(f"{service} returned an error ({resp.status_code}).")
    try:
        return resp.json()
    except ValueError as exc:
        raise UpstreamError(f"{service} returned an invalid response.") from exc
