"""TRANSFORM: clean the extracted data and shape it for loading.

Produces
--------
summary : one row per team -> team, goals, assists, ballon_dors,
          club_trophies, country_trophies
seasons : one row per season + team + competition (scraped from ronaldostats.app)
totals  : career-style totals for the dashboard and alerts

For teams whose seasons are not on ronaldostats.app, goals are filled from
goals_by_team.csv (the historical fallback extracted by extract.py).
"""
import logging
import re

import pandas as pd

from pipeline import config

logger = logging.getLogger(__name__)


class TransformError(Exception):
    """Raised when the data fails a quality check."""


def clean_team_name(raw) -> str:
    """'  AL-NASSR FC ' -> 'Al Nassr'   (uses TEAM_ALIASES in config)."""
    if not isinstance(raw, str) or not raw.strip():
        return "Unknown"
    simple = re.sub(r"[^a-z0-9 ]", " ", raw.lower())
    simple = " ".join(w for w in simple.split() if w not in {"fc", "cf", "sc", "afc"})
    return config.TEAM_ALIASES.get(simple, raw.strip().title())


def _clean_seasons(scraped_stats: pd.DataFrame) -> pd.DataFrame:
    df = scraped_stats.copy()
    df["team"] = df["team"].map(clean_team_name)
    df["competition"] = df["competition"].fillna("Unknown").str.strip()
    for col in ("appearances", "goals", "assists"):
        missing = df[col].isna().sum()
        if missing:
            logger.info("%d row(s) had no %s value; counted as 0", missing, col)
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

    # The API lists competitions he was registered for but didn't play in
    df = df[(df["appearances"] > 0) | (df["goals"] > 0) | (df["assists"] > 0)]
    # Same season/team/competition twice would double count -> keep one
    df = df.drop_duplicates(subset=["season", "team", "competition"], keep="last")
    return (df[["season", "team", "competition", "appearances", "goals", "assists"]]
            .sort_values(["season", "goals"], ascending=[True, False])
            .reset_index(drop=True))


def _honours_by_team(honours: dict) -> pd.DataFrame:
    counts: dict[str, dict] = {}

    def bump(team, column, n=1):
        row = counts.setdefault(clean_team_name(team),
                                {"ballon_dors": 0, "club_trophies": 0, "country_trophies": 0})
        row[column] += n

    for award in honours["ballon_dors"]:
        bump(award["team"], "ballon_dors")
    for team, trophies in honours["club_trophies"].items():
        bump(team, "club_trophies", len(trophies))
    for team, trophies in honours["country_trophies"].items():
        bump(team, "country_trophies", len(trophies))
    return pd.DataFrame([{"team": t, **c} for t, c in counts.items()])


def _merge_historical(summary: pd.DataFrame, historical: pd.DataFrame) -> pd.DataFrame:
    """Fill goals for teams whose API data is missing using the historical CSV.

    Applies TEAM_ALIASES to historical team names so spellings match, then
    fills only rows where goals is currently NA (i.e. the API had nothing).
    """
    if historical.empty:
        return summary

    hist = historical.copy()
    hist["team"] = hist["team"].map(clean_team_name)
    hist = hist.groupby("team", as_index=False)["historical_goals"].sum()

    merged = summary.merge(hist, on="team", how="left")
    # Only replace where the API gave no data at all
    mask = merged["goals"].isna()
    if mask.any():
        filled = merged.loc[mask, "historical_goals"]
        merged.loc[mask, "goals"] = filled
        teams_filled = merged.loc[mask, "team"].tolist()
        logger.info("Filled historical goals for: %s", teams_filled)
    merged = merged.drop(columns="historical_goals")
    return merged


def _validate(summary: pd.DataFrame, seasons: pd.DataFrame) -> None:
    """Data quality checks: fail loudly instead of loading bad data."""
    if summary.empty:
        raise TransformError("Final table is empty")
    if summary["team"].duplicated().any():
        raise TransformError(
            f"Duplicate teams: {summary.loc[summary['team'].duplicated(), 'team'].tolist()}")
    numeric = [c for c in config.FINAL_COLUMNS if c != "team"]
    if (summary[numeric].fillna(0) < 0).any().any() or \
       (seasons[["appearances", "goals", "assists"]] < 0).any().any():
        raise TransformError("Negative numbers found")
    if (seasons["goals"] > 100).any():
        raise TransformError("A single competition-season has over 100 goals: bad data?")


def transform(extracted: dict) -> dict:
    seasons = _clean_seasons(extracted["scraped_stats"])
    by_team = seasons.groupby("team", as_index=False)[["goals", "assists"]].sum()
    honours = _honours_by_team(extracted["honours"])

    df = by_team.merge(honours, on="team", how="outer")
    for col in ("ballon_dors", "club_trophies", "country_trophies"):
        df[col] = df[col].fillna(0).astype(int)

    # Teams with honours but no scraped rows keep goals/assists as NA initially
    # so the website shows "—" rather than a misleading zero.
    df["goals"] = df["goals"].astype("Int64")
    df["assists"] = df["assists"].astype("Int64")

    # Fill any NA goals from the historical CSV (career totals fallback)
    df = _merge_historical(df, extracted.get("historical", pd.DataFrame()))
    df["goals"] = df["goals"].astype("Int64")
    df["assists"] = df["assists"].astype("Int64")

    order = {team: i for i, team in enumerate(config.TEAM_ORDER)}
    df["_order"] = df["team"].map(order).fillna(len(order))
    summary = (df.sort_values(["_order", "team"]).drop(columns="_order")
                 .reset_index(drop=True)[config.FINAL_COLUMNS])

    _validate(summary, seasons)

    # career_goals: best available total per team summed across the whole career.
    # Teams covered by the API use live data; older teams use the historical CSV.
    # This is what the website "Career Goals" counter displays.
    career_goals = int(summary["goals"].fillna(0).astype(int).sum())

    totals = {
        "goals": int(seasons["goals"].sum()),       # scraped seasons only (alerts/DB)
        "career_goals": career_goals,               # full career: API + historical CSV
        "assists": int(seasons["assists"].sum()),
        "appearances": int(seasons["appearances"].sum()),
        "ballon_dors": int(summary["ballon_dors"].sum()),
        "club_trophies": int(summary["club_trophies"].sum()),
        "country_trophies": int(summary["country_trophies"].sum()),
        "seasons_covered": sorted(int(s) for s in seasons["season"].unique()),
    }
    logger.info(
        "Transform: %d teams, %d season rows | "
        "Scraped goals=%d  career goals=%d  assists=%d (seasons %s)",
        len(summary), len(seasons),
        totals["goals"], totals["career_goals"], totals["assists"],
        totals["seasons_covered"])
    return {"summary": summary, "seasons": seasons, "totals": totals,
            "honours": extracted["honours"]}
