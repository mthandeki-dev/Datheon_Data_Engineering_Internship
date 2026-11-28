"""EXTRACT: pull Ronaldo's data from its sources.

Sources
-------
1. API-Football /players  -> appearances, goals, assists per season,
                             team and competition (live)
2. data/raw/honours.json  -> Ballon d'Ors, club and country trophies
                             (manual reference file; no API has these)
3. data/raw/goals_by_team.csv -> career goal totals broken down by foot/header
                             (historical data; used as fallback for teams
                              not covered by the API's season range)

Extract only GETS the data and checks it arrived in a usable shape.
Cleaning and combining happens in transform.py.
"""
import json
import logging

import pandas as pd

from pipeline import config
from pipeline.api_client import APIError, call_api

logger = logging.getLogger(__name__)


class ExtractError(Exception):
    """Raised when a source can't be read. The pipeline treats this as a failure."""


# ---------------------------------------------------------------------------
# 1. API-Football
# ---------------------------------------------------------------------------
def _flatten(payload: dict, season: int) -> list[dict]:
    """One API payload -> one flat row per team + competition."""
    rows = []
    for item in payload.get("response", []):
        name = item["player"]["name"] or ""
        full = f"{item['player'].get('firstname', '')} {item['player'].get('lastname', '')}"
        if "ronaldo" not in f"{name} {full}".lower():
            raise ExtractError(f"PLAYER_ID {config.PLAYER_ID} returned '{name}', "
                               "not Ronaldo. Check PLAYER_ID in .env.")
        for stat in item.get("statistics", []):
            rows.append({
                "season": season,
                "team": stat["team"]["name"],
                "competition": stat["league"]["name"],
                "country": stat["league"].get("country"),
                "appearances": stat["games"].get("appearences"),   # API's spelling
                "goals": stat["goals"].get("total"),
                "assists": stat["goals"].get("assists"),
            })
    return rows


def extract_api_stats() -> pd.DataFrame:
    """Fetch every season in config.SEASONS; skip seasons the plan refuses."""
    all_rows, failed = [], {}
    for season in config.SEASONS:
        try:
            payload = call_api("players", {"id": config.PLAYER_ID, "season": season})
            rows = _flatten(payload, season)
            if not rows:
                logger.warning("Season %s: API returned no stats for Ronaldo", season)
            all_rows.extend(rows)
        except APIError as exc:
            # One refused season shouldn't kill the run: log it and carry on
            logger.warning("Season %s skipped: %s", season, exc)
            failed[season] = str(exc)

    if not all_rows:
        raise ExtractError("No API data for any season "
                           f"{config.SEASONS}. Reasons: {failed}. "
                           "If the free plan limits seasons, set SEASONS in .env.")

    df = pd.DataFrame(all_rows)
    logger.info("API extract: %d rows, seasons %s; skipped: %s",
                len(df), sorted(df["season"].unique().tolist()),
                list(failed) or "none")
    return df


# ---------------------------------------------------------------------------
# 2. Manual file: honours
# ---------------------------------------------------------------------------
def extract_honours() -> dict:
    """Read the Ballon d'Or and trophies file and check its structure."""
    if not config.HONOURS_FILE.exists():
        raise ExtractError(f"Missing file: {config.HONOURS_FILE}")

    try:
        honours = json.loads(config.HONOURS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ExtractError(f"{config.HONOURS_FILE.name} is not valid JSON: {exc}") from exc

    for key in ("ballon_dors", "club_trophies", "country_trophies"):
        if key not in honours:
            raise ExtractError(f"{config.HONOURS_FILE.name} has no '{key}' section")

    logger.info("Read honours: %d Ballon d'Ors, %d club trophies, %d country trophies",
                len(honours["ballon_dors"]),
                sum(len(v) for v in honours["club_trophies"].values()),
                sum(len(v) for v in honours["country_trophies"].values()))
    return honours


# ---------------------------------------------------------------------------
# 3. Historical CSV: career goals by team
# ---------------------------------------------------------------------------
def extract_historical_csv() -> pd.DataFrame:
    """Read goals_by_team.csv for historical career goal totals by team.

    Totals are computed from the shot-type columns (left_foot + right_foot
    + headers + other). Used as a fallback in transform for teams whose
    seasons aren't available in the API's subscription plan.
    """
    if not config.HISTORICAL_CSV.exists():
        logger.warning("Historical CSV not found: %s — skipping", config.HISTORICAL_CSV)
        return pd.DataFrame(columns=["team", "historical_goals"])

    df = pd.read_csv(config.HISTORICAL_CSV)
    for col in ("left_foot", "right_foot", "headers", "other"):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    df["historical_goals"] = (
        df["left_foot"] + df["right_foot"] + df["headers"] + df["other"]
    ).astype(int)
    df["team"] = df["team"].str.strip()
    result = df[["team", "historical_goals"]].copy()
    logger.info("Historical CSV extract: %d teams, goals: %s",
                len(result),
                dict(zip(result["team"], result["historical_goals"])))
    return result


def extract_all() -> dict:
    """Run every extractor and hand the results to transform."""
    return {
        "api_stats": extract_api_stats(),
        "honours": extract_honours(),
        "historical": extract_historical_csv(),
    }


if __name__ == "__main__":
    # Quick manual test:  python -m pipeline.extract
    from pipeline.logging_setup import setup_logging
    setup_logging()
    result = extract_all()
    print(result["api_stats"].to_string(index=False))
    print("\nHistorical CSV:")
    print(result["historical"].to_string(index=False))
