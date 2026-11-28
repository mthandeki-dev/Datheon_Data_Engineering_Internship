"""A small, reusable client for API-Football (v3.football.api-sports.io).

Every request in the project goes through call_api(), so authentication,
error handling, quota tracking and saving raw responses live in ONE place.

When USE_SAMPLE_DATA=true in .env, reads from tests/sample_player_response.json
instead of calling the live API. Useful for offline development and testing.
"""
import json
import logging
import re
import time
from datetime import date

import requests

from pipeline import config

logger = logging.getLogger(__name__)


class APIError(Exception):
    """Raised when the API can't give us usable data."""


def _cache_path(path: str, params: dict):
    """data/raw/api/<endpoint>_<params>_<YYYYMMDD>.json"""
    name = path.strip("/").replace("/", "_") or "root"
    if params:
        name += "_" + "_".join(f"{k}-{v}" for k, v in sorted(params.items()))
    name = re.sub(r"[^A-Za-z0-9_.-]", "", name)
    return config.API_RAW_DIR / f"{name}_{date.today():%Y%m%d}.json"


def _load_sample(params: dict) -> dict:
    """Return one season's payload from the local sample file."""
    if not config.SAMPLE_DATA_FILE.exists():
        raise APIError(f"Sample data file not found: {config.SAMPLE_DATA_FILE}")
    all_samples = json.loads(config.SAMPLE_DATA_FILE.read_text(encoding="utf-8"))
    season = str(params.get("season", ""))
    if season not in all_samples:
        # Mimic the API refusing a season the free plan can't see
        logger.info("Sample data: no entry for season %s, returning empty payload", season)
        return {"errors": {"plan": "No sample data for this season."}, "response": []}
    logger.info("Sample data: returning season %s from %s", season,
                config.SAMPLE_DATA_FILE.name)
    return all_samples[season]


def call_api(path: str, params: dict | None = None, use_cache: bool = True) -> dict:
    """GET one endpoint and return its JSON body.

    Responses are saved to data/raw/api/. If the same request was already
    made today, the saved copy is reused, so re-running the pipeline while
    testing doesn't use up the free plan's 100 requests a day.
    """
    params = params or {}

    if config.USE_SAMPLE_DATA:
        return _load_sample(params)

    if not config.API_KEY:
        raise APIError("API_FOOTBALL_KEY is missing. Add it to your .env file.")

    config.API_RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = _cache_path(path, params)
    if use_cache and cache_file.exists():
        logger.info("Using today's saved response: %s", cache_file.name)
        return json.loads(cache_file.read_text(encoding="utf-8"))

    url = config.API_BASE_URL + "/" + path.lstrip("/")
    try:
        response = requests.get(url, headers={"x-apisports-key": config.API_KEY},
                                params=params, timeout=config.REQUEST_TIMEOUT)
    except requests.RequestException as exc:      # no internet, timeout, DNS...
        raise APIError(f"Could not reach {url}: {exc}") from exc

    if response.status_code != 200:
        raise APIError(f"HTTP {response.status_code} from {path}: {response.text[:200]}")

    try:
        payload = response.json()
    except ValueError as exc:
        raise APIError(f"{path} did not return JSON: {response.text[:200]}") from exc

    # API-Football usually answers HTTP 200 and reports problems (wrong key,
    # season not in your plan, daily quota used up) in the "errors" field.
    if payload.get("errors"):
        raise APIError(f"API refused {path} {params}: {payload['errors']}")

    remaining = response.headers.get("x-ratelimit-requests-remaining", "?")
    logger.info("API OK %s %s (requests left today: %s)", path, params, remaining)

    cache_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    time.sleep(config.API_CALL_DELAY)   # stay under the 10-calls-a-minute limit
    return payload
