"""EXTRACT: pull Ronaldo's data from its sources.

Sources
-------
1. ronaldostats.app  -> appearances and goals per season, team and competition
                        (scraped from the Season Statistics table; assists not
                         published on the site so they are set to 0)
2. data/raw/honours.json  -> Ballon d'Ors, club and country trophies
                             (manual reference file; no public source has these)
3. data/raw/goals_by_team.csv -> career goal totals broken down by foot/header
                             (historical fallback for teams not on the site)

Extract only GETS the data and checks it arrived in a usable shape.
Cleaning and combining happens in transform.py.
"""
import json
import logging
import re
from datetime import date

import pandas as pd
import requests
from bs4 import BeautifulSoup

from pipeline import config

logger = logging.getLogger(__name__)


class ExtractError(Exception):
    """Raised when a source can't be read. The pipeline treats this as a failure."""


class ScrapeError(ExtractError):
    """Raised when the ronaldostats.app page can't be parsed."""


# ---------------------------------------------------------------------------
# 1. Web scraper: ronaldostats.app Season Statistics table
# ---------------------------------------------------------------------------

def _fetch_html() -> str:
    """Return the HTML for ronaldostats.app.

    If USE_SAMPLE_DATA is set, reads from SAMPLE_DATA_FILE instead of
    fetching live. Otherwise checks for a cached file from today before
    making a network request (avoids hammering the site on repeated runs).
    """
    if config.USE_SAMPLE_DATA:
        if not config.SAMPLE_DATA_FILE.exists():
            raise ScrapeError(
                f"USE_SAMPLE_DATA=true but sample file not found: {config.SAMPLE_DATA_FILE}"
            )
        logger.info("Using sample HTML: %s", config.SAMPLE_DATA_FILE)
        return config.SAMPLE_DATA_FILE.read_text(encoding="utf-8")

    today_str = date.today().strftime("%Y%m%d")
    config.SCRAPER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = config.SCRAPER_CACHE_DIR / f"ronaldostats_{today_str}.html"

    if cache_file.exists():
        logger.info("Using cached HTML: %s", cache_file)
        return cache_file.read_text(encoding="utf-8")

    logger.info("Fetching %s …", config.SCRAPER_URL)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    try:
        resp = requests.get(
            config.SCRAPER_URL,
            headers=headers,
            timeout=config.REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise ScrapeError(f"Could not fetch {config.SCRAPER_URL}: {exc}") from exc

    html = resp.text
    cache_file.write_text(html, encoding="utf-8")
    logger.info("Cached HTML to %s (%d bytes)", cache_file, len(html))
    return html


def _int_or_zero(text: str) -> int:
    """Convert a table cell value to int; treat n/a, dashes, blank as 0."""
    cleaned = str(text).strip().lower()
    if not cleaned or cleaned in {"n/a", "-", "–", "—", "null"}:
        return 0
    try:
        return int(re.sub(r"[^\d]", "", cleaned) or "0")
    except ValueError:
        return 0


def _season_year(text: str) -> int | None:
    """'2002/03' or '2002-03' -> 2002; returns None if no year found."""
    m = re.search(r"\b(19|20)\d{2}\b", str(text))
    return int(m.group()) if m else None


def _find_stats_table(soup: BeautifulSoup):
    """Return the Season Statistics <table> element, or None."""
    # Strategy 1: anchor with id="goalsbyseason"
    anchor = soup.find(id="goalsbyseason")
    if anchor:
        tbl = anchor.find_next("table")
        if tbl:
            return tbl

    # Strategy 2: scan all tables for headers matching "season" and "division"
    for tbl in soup.find_all("table"):
        headers = [th.get_text(" ", strip=True).lower() for th in tbl.find_all("th")]
        if any("season" in h for h in headers) and any("division" in h or "league" in h for h in headers):
            return tbl

    return None


def _parse_season_table(html: str) -> list[dict]:
    """Parse the Season Statistics HTML table into a list of row dicts.

    The table has 15 columns (0-based):
      0  Club          1  Season        2  Division (league name)
      3  League Apps   4  League Goals
      5  NatCup Apps   6  NatCup Goals
      7  LeagueCup Apps 8 LeagueCup Goals
      9  Continental Apps 10 Continental Goals
      11 Other Apps    12 Other Goals
      13 Total Apps    14 Total Goals   <- derived; we ignore these
    """
    soup = BeautifulSoup(html, "html.parser")
    tbl = _find_stats_table(soup)
    if tbl is None:
        raise ScrapeError(
            "Could not locate the Season Statistics table on ronaldostats.app. "
            "The page layout may have changed."
        )

    comp_map = [
        # (apps_col, goals_col, competition_name_or_None)
        # None means "use the Division cell value"
        (3,  4,  None),          # League — name comes from Division column
        (5,  6,  "National Cup"),
        (7,  8,  "League Cup"),
        (9,  10, "Continental"),
        (11, 12, "Other"),
    ]

    rows = []
    current_club = None

    for tr in tbl.find_all("tr"):
        cells = tr.find_all(["td", "th"])
        if len(cells) < 13:
            continue

        # Strip any <img> badges from the club cell
        club_cell = cells[0]
        for img in club_cell.find_all("img"):
            img.decompose()
        club_text = club_cell.get_text(" ", strip=True)
        if club_text:
            current_club = club_text

        season_text = cells[1].get_text(" ", strip=True)
        season_year = _season_year(season_text)
        if season_year is None:
            continue   # header row or non-data row

        division = cells[2].get_text(" ", strip=True)

        for apps_col, goals_col, comp_label in comp_map:
            if goals_col >= len(cells):
                continue
            apps  = _int_or_zero(cells[apps_col].get_text(" ", strip=True))
            goals = _int_or_zero(cells[goals_col].get_text(" ", strip=True))
            if apps == 0 and goals == 0:
                continue   # not registered for this competition that season

            comp = division if comp_label is None else comp_label

            rows.append({
                "season":      season_year,
                "team":        current_club or "Unknown",
                "competition": comp or "Unknown",
                "country":     None,
                "appearances": apps,
                "goals":       goals,
                "assists":     0,   # not published on ronaldostats.app
            })

    return rows


def extract_scraped_stats() -> pd.DataFrame:
    """Scrape ronaldostats.app and return a DataFrame of season-level stats."""
    html = _fetch_html()
    rows = _parse_season_table(html)

    if not rows:
        raise ScrapeError(
            "Scraper returned zero rows. The page parsed but no data was found. "
            "Check the table structure on ronaldostats.app."
        )

    df = pd.DataFrame(rows)
    logger.info(
        "Scrape extract: %d rows, clubs: %s, seasons %s–%s",
        len(df),
        sorted(df["team"].unique().tolist()),
        int(df["season"].min()),
        int(df["season"].max()),
    )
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
    seasons aren't available on ronaldostats.app.

    The TOTAL summary row (team name starts with "TOTAL") is stripped out
    before returning so it doesn't appear as a spurious team in the pipeline.
    Its grand total is logged for reference.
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

    total_mask = df["team"].str.upper().str.startswith("TOTAL")
    if total_mask.any():
        grand_total = int(df.loc[total_mask, "historical_goals"].iloc[0])
        logger.info("Historical CSV grand total (from TOTAL row): %d goals", grand_total)
    df = df[~total_mask].copy()

    result = df[["team", "historical_goals"]].copy()
    logger.info("Historical CSV extract: %d teams, goals: %s",
                len(result),
                dict(zip(result["team"], result["historical_goals"])))
    return result


def extract_all() -> dict:
    """Run every extractor and hand the results to transform."""
    return {
        "scraped_stats": extract_scraped_stats(),
        "honours":       extract_honours(),
        "historical":    extract_historical_csv(),
    }


if __name__ == "__main__":
    # Quick manual test:  python -m pipeline.extract
    from pipeline.logging_setup import setup_logging
    setup_logging()
    result = extract_all()
    print(result["scraped_stats"].to_string(index=False))
    print("\nHistorical CSV:")
    print(result["historical"].to_string(index=False))
