"""EXTRACT: pull Ronaldo's data from its sources, unchanged.

Sources
-------
1. API-Football  -> goals, appearances, assists, penalties per season,
                    team and competition (live data)
2. goals_by_team.csv -> left foot / right foot / headers split (manual)
3. honours.json      -> Ballon d'Ors, club and country trophies (manual)

Extract's only job is to GET the data and check it arrived in the shape
we expect. Cleaning and combining happens in transform.py.
"""
import json
import logging
import time
from datetime import date

import pandas as pd
import requests

from pipeline import config

logger = logging.getLogger(__name__)


class ExtractError(Exception):
    """Raised when a source can't be read. The pipeline treats this as a failure."""


# ---------------------------------------------------------------------------
# 1. API-Football
# ---------------------------------------------------------------------------
def _call_api(endpoint: str, params: dict) -> dict:
    """Make one GET request to API-Football and return the JSON body."""
    url = f"{config.API_BASE_URL}/{endpoint}"
    headers = {"x-apisports-key": config.API_KEY}

    try:
        response = requests.get(url, headers=headers, params=params,
                                timeout=config.REQUEST_TIMEOUT)
        response.raise_for_status()           # 4xx / 5xx -> exception
    except requests.RequestException as exc:  # network down, timeout, 500...
        raise ExtractError(f"Request to {url} failed: {exc}") from exc

    payload = response.json()

    # API-Football often answers HTTP 200 but puts problems (bad key,
    # season not in your plan, quota used up) in an "errors" field.
    if payload.get("errors"):
        raise ExtractError(f"API refused {params}: {payload['errors']}")

    remaining = response.headers.get("x-ratelimit-requests-remaining", "?")
    logger.info("API call OK %s %s (requests left today: %s)",
                endpoint, params, remaining)
    return payload


def _fetch_season(season: int) -> dict:
    """Return the raw API payload for one season.

    Each response is saved to data/raw/api/. If today's file already exists
    we reuse it instead of calling the API again, which protects the
    100-requests-a-day free quota when you re-run the pipeline.
    """
    if config.USE_SAMPLE_DATA:
        samples = json.loads(config.SAMPLE_API_FILE.read_text())
        logger.info("Season %s: using SAMPLE data (no API call)", season)
        return samples.get(str(season), {"response": []})

    config.API_RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = config.API_RAW_DIR / (
        f"player_{config.PLAYER_ID}_{season}_{date.today():%Y%m%d}.json")

    if cache_file.exists():
        logger.info("Season %s: reusing today's saved response %s",
                    season, cache_file.name)
        return json.loads(cache_file.read_text())

    payload = _call_api("players", {"id": config.PLAYER_ID, "season": season})
    cache_file.write_text(json.dumps(payload, indent=2))
    time.sleep(config.API_CALL_DELAY)  # stay under the per-minute limit
    return payload


def _flatten(payload: dict, season: int) -> list[dict]:
    """Turn one nested API payload into flat rows (one per team + competition)."""
    rows = []
    for item in payload.get("response", []):
        name = item["player"]["name"]
        if "ronaldo" not in name.lower():
            raise ExtractError(
                f"PLAYER_ID {config.PLAYER_ID} returned '{name}', not Ronaldo. "
                "Check PLAYER_ID in config.py.")

        for stat in item["statistics"]:
            rows.append({
                "season": season,
                "team": stat["team"]["name"],
                "competition": stat["league"]["name"],
                "country": stat["league"]["country"],
                "appearances": stat["games"]["appearences"],  # API's spelling
                "goals": stat["goals"]["total"],
                "assists": stat["goals"]["assists"],
                "penalties_scored": stat["penalty"]["scored"],
            })
    return rows


def extract_api_stats() -> pd.DataFrame:
    """Fetch every season in config.SEASONS and return one flat DataFrame."""
    if not config.USE_SAMPLE_DATA and not config.API_KEY:
        raise ExtractError("API_FOOTBALL_KEY is missing. Add it to your .env file.")

    all_rows, failed = [], []
    for season in config.SEASONS:
        try:
            payload = _fetch_season(season)
            rows = _flatten(payload, season)
            if not rows:
                logger.warning("Season %s: API returned no stats", season)
            all_rows.extend(rows)
        except ExtractError as exc:
            # One bad season shouldn't kill the run, so log it and move on
            logger.warning("Season %s skipped: %s", season, exc)
            failed.append(season)

    if not all_rows:
        raise ExtractError(f"No API data extracted. Failed seasons: {failed}")

    df = pd.DataFrame(all_rows)
    logger.info("API extract: %d rows from %d season(s); failed: %s",
                len(df), df["season"].nunique(), failed or "none")
    return df


# ---------------------------------------------------------------------------
# 2 & 3. Manual reference files
# ---------------------------------------------------------------------------
def extract_body_parts() -> pd.DataFrame:
    """Read the left foot / right foot / headers file."""
    if not config.GOALS_FILE.exists():
        raise ExtractError(f"Missing file: {config.GOALS_FILE}")

    df = pd.read_csv(config.GOALS_FILE)
    expected = {"team", "left_foot", "right_foot", "headers"}
    missing = expected - set(df.columns)
    if missing:
        raise ExtractError(f"{config.GOALS_FILE.name} is missing columns: {missing}")

    logger.info("Read %d rows from %s", len(df), config.GOALS_FILE.name)
    return df


def extract_honours() -> dict:
    """Read the Ballon d'Or and trophies file."""
    if not config.HONOURS_FILE.exists():
        raise ExtractError(f"Missing file: {config.HONOURS_FILE}")

    try:
        honours = json.loads(config.HONOURS_FILE.read_text())
    except json.JSONDecodeError as exc:
        raise ExtractError(f"{config.HONOURS_FILE.name} is not valid JSON: {exc}") from exc

    for key in ("ballon_dors", "club_trophies", "country_trophies"):
        if key not in honours:
            raise ExtractError(f"{config.HONOURS_FILE.name} has no '{key}' section")

    logger.info("Read honours from %s", config.HONOURS_FILE.name)
    return honours


# ---------------------------------------------------------------------------
# Entry point used by the pipeline
# ---------------------------------------------------------------------------
def extract_all() -> dict:
    """Run every extractor and hand the results to transform."""
    return {
        "api_stats": extract_api_stats(),
        "body_parts": extract_body_parts(),
        "honours": extract_honours(),
    }


if __name__ == "__main__":
    # Quick manual test:  python -m pipeline.extract
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s | %(levelname)s | %(message)s")
    data = extract_all()
    print("\n--- API stats ---")
    print(data["api_stats"].to_string(index=False))
    print("\n--- Body parts (manual) ---")
    print(data["body_parts"].to_string(index=False))
    print("\nBallon d'Ors in honours.json:", len(data["honours"]["ballon_dors"]))
