"""Live ingest from the OpenEI Utility Rate Database.

This is the production path. It is not exercised in the sandbox, which has no
egress to api.openei.org, so the fixtures in `fixtures/` are URDB-shaped and
run through `rates.parse_urdb` unchanged. Pull real tariffs with:

    export OPENEI_API_KEY=...
    tarifflab fetch-rate --label 5e3a4b1f5457a3d05b8d4f2c

A free key comes from https://openei.org/services/api/signup/ (the demo key
`DEMO_KEY` also works at a low rate limit).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .rates import RateSchedule, parse_urdb

BASE_URL = "https://api.openei.org/utility_rates"
CACHE_DIR = Path(os.environ.get("TARIFFLAB_CACHE", "data/raw/urdb"))


class UrdbError(RuntimeError):
    pass


def _api_key(explicit: str | None = None) -> str:
    key = explicit or os.environ.get("OPENEI_API_KEY")
    if not key:
        raise UrdbError(
            "no API key: set OPENEI_API_KEY or pass --api-key "
            "(sign up at https://openei.org/services/api/signup/)"
        )
    return key


def _get(params: dict, timeout: float = 30.0) -> dict:
    url = f"{BASE_URL}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.URLError as exc:  # pragma: no cover - network path
        raise UrdbError(
            f"URDB request failed ({exc}). If you are running in a sandbox with "
            "restricted egress, download the rate JSON elsewhere and use "
            "`rates.load_rate` on the saved file."
        ) from exc


def search_rates(
    utility: str,
    sector: str = "Residential",
    limit: int = 25,
    api_key: str | None = None,
    approved_only: bool = True,
) -> list[dict]:
    """Return summary records (label, name, startdate) for a utility."""
    params = {
        "version": "latest",
        "format": "json",
        "api_key": _api_key(api_key),
        "ratesforutility": utility,
        "sector": sector,
        "limit": limit,
        "detail": "minimal",
    }
    if approved_only:
        params["approved"] = "true"
    return _get(params).get("items", [])


def fetch_rate(
    label: str,
    api_key: str | None = None,
    price_to_compare: float | None = None,
    cache: bool = True,
) -> RateSchedule:
    """Fetch one tariff by URDB label and parse it."""
    cached = CACHE_DIR / f"{label}.json"
    if cache and cached.exists():
        record = json.loads(cached.read_text())
    else:
        params = {
            "version": "latest",
            "format": "json",
            "api_key": _api_key(api_key),
            "getpage": label,
            "detail": "full",
            "limit": 1,
        }
        items = _get(params).get("items", [])
        if not items:
            raise UrdbError(f"no URDB record for label {label!r}")
        record = items[0]
        if cache:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps(record, indent=2))
    return parse_urdb(record, price_to_compare=price_to_compare)
