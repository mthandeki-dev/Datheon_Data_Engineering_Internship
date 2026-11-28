"""LOAD: save the transformed data where people and other code can use it.

Targets
-------
1. SQLite database (data/processed/cr7.db)
   - runs           : one row per pipeline run (success/failure, timing)
   - team_snapshots : the final table, stamped with each run's id
   - season_stats   : scraped rows per season/team/competition (used for alerts)
   - totals_history : totals per successful run (used for the website chart)
2. CSV (data/processed/cr7_summary.csv) : latest table, easy to open in Excel
3. website/data/data.js                 : what the website displays
"""
import json
import logging
import sqlite3
from contextlib import closing
from datetime import datetime

from pipeline import config

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL,          -- running / success / failed
    message     TEXT
);
CREATE TABLE IF NOT EXISTS team_snapshots (
    run_id           INTEGER NOT NULL REFERENCES runs(run_id),
    team             TEXT NOT NULL,
    goals            INTEGER,
    assists          INTEGER,
    ballon_dors      INTEGER NOT NULL,
    club_trophies    INTEGER NOT NULL,
    country_trophies INTEGER NOT NULL,
    PRIMARY KEY (run_id, team)
);
CREATE TABLE IF NOT EXISTS season_stats (
    run_id      INTEGER NOT NULL REFERENCES runs(run_id),
    season      INTEGER NOT NULL,
    team        TEXT NOT NULL,
    competition TEXT NOT NULL,
    appearances INTEGER NOT NULL,
    goals       INTEGER NOT NULL,
    assists     INTEGER NOT NULL,
    PRIMARY KEY (run_id, season, team, competition)
);
CREATE TABLE IF NOT EXISTS totals_history (
    run_id      INTEGER PRIMARY KEY REFERENCES runs(run_id),
    captured_at TEXT NOT NULL,
    goals       INTEGER NOT NULL,
    assists     INTEGER NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DATABASE_FILE)
    conn.executescript(SCHEMA)
    return conn


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# --- run bookkeeping ------------------------------------------------------
def start_run() -> int:
    with closing(_connect()) as conn, conn:
        cur = conn.execute("INSERT INTO runs (started_at, status) VALUES (?, 'running')",
                           (_now(),))
        return cur.lastrowid


def finish_run(run_id: int, status: str, message: str = "") -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("UPDATE runs SET finished_at=?, status=?, message=? WHERE run_id=?",
                     (_now(), status, message[:1000], run_id))


def get_previous_season_rows() -> tuple[list[dict], str | None]:
    """Season rows from the most recent successful run ([] on the first run)."""
    with closing(_connect()) as conn:
        last = conn.execute("SELECT run_id, captured_at FROM totals_history "
                            "ORDER BY run_id DESC LIMIT 1").fetchone()
        if not last:
            return [], None
        rows = conn.execute("SELECT season, team, competition, goals, assists "
                            "FROM season_stats WHERE run_id=?", (last[0],)).fetchall()
    return ([{"season": r[0], "team": r[1], "competition": r[2],
              "goals": r[3], "assists": r[4]} for r in rows], last[1])


def get_history(limit: int = 60) -> list[dict]:
    with closing(_connect()) as conn:
        rows = conn.execute("SELECT captured_at, goals, assists FROM totals_history "
                            "ORDER BY run_id DESC LIMIT ?", (limit,)).fetchall()
    return [{"date": r[0], "goals": r[1], "assists": r[2]} for r in reversed(rows)]


# --- loaders --------------------------------------------------------------
def load_to_database(run_id: int, transformed: dict) -> None:
    df = transformed["summary"]
    records = [
        (run_id, r.team,
         None if r.goals is None or str(r.goals) == "<NA>" else int(r.goals),
         None if r.assists is None or str(r.assists) == "<NA>" else int(r.assists),
         int(r.ballon_dors), int(r.club_trophies), int(r.country_trophies))
        for r in df.itertuples(index=False)
    ]
    season_records = [(run_id, int(r.season), r.team, r.competition,
                       int(r.appearances), int(r.goals), int(r.assists))
                      for r in transformed["seasons"].itertuples(index=False)]
    totals = transformed["totals"]
    with closing(_connect()) as conn, conn:   # one transaction: all or nothing
        conn.executemany("INSERT INTO team_snapshots VALUES (?,?,?,?,?,?,?)", records)
        conn.executemany("INSERT INTO season_stats VALUES (?,?,?,?,?,?,?)", season_records)
        conn.execute("INSERT INTO totals_history VALUES (?,?,?,?)",
                     (run_id, _now(), totals["goals"], totals["assists"]))
    logger.info("Loaded %d team rows and %d season rows into %s (run %d)",
                len(records), len(season_records), config.DATABASE_FILE.name, run_id)


def load_to_csv(transformed: dict) -> None:
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    transformed["summary"].to_csv(config.OUTPUT_CSV, index=False)
    seasons_csv = config.OUTPUT_CSV.with_name("cr7_seasons.csv")
    transformed["seasons"].to_csv(seasons_csv, index=False)
    logger.info("Wrote %s and %s", config.OUTPUT_CSV.name, seasons_csv.name)


def load_season_files(transformed: dict) -> None:
    """Write one JSON file per season to website/data/seasons/.

    Filename format: {start_year}-{end_2digit}.json  e.g. 2002-03.json
    Each file contains the season totals and a per-competition breakdown.
    """
    seasons_dir = config.WEBSITE_DATA_FILE.parent / "seasons"
    seasons_dir.mkdir(parents=True, exist_ok=True)

    df = transformed["seasons"]
    written = 0
    for season_year, group in df.groupby("season"):
        start = int(season_year)
        end   = str(start + 1)[-2:]
        label = f"{start}-{end}"

        competitions = [
            {
                "team":        r.team,
                "competition": r.competition,
                "appearances": int(r.appearances),
                "goals":       int(r.goals),
                "assists":     int(r.assists),
            }
            for r in group.sort_values("goals", ascending=False).itertuples(index=False)
        ]
        payload = {
            "season":            label,
            "total_goals":       int(group["goals"].sum()),
            "total_assists":     int(group["assists"].sum()),
            "total_appearances": int(group["appearances"].sum()),
            "competitions":      competitions,
        }
        out = seasons_dir / f"{label}.json"
        out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        written += 1

    logger.info("Wrote %d season JSON files to %s", written, seasons_dir)


def load_to_website(transformed: dict, change: dict | None = None) -> None:
    """Write website/data/data.js. A .js file (not .json) means the site
    works by double-clicking index.html, no web server needed for now."""
    df = transformed["summary"].astype(object).where(transformed["summary"].notna(), None)
    payload = {
        "generated_at": _now(),
        "player": config.PLAYER_NAME,
        "totals": transformed["totals"],
        "teams": df.to_dict(orient="records"),
        "seasons": transformed["seasons"].to_dict(orient="records"),
        "honours": transformed["honours"],
        "history": get_history(),
        "last_change": change,
    }
    config.WEBSITE_DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.WEBSITE_DATA_FILE.write_text(
        "// Generated by the ETL pipeline. Do not edit by hand.\n"
        f"window.CR7_DATA = {json.dumps(payload, indent=2, ensure_ascii=False, default=int)};\n",
        encoding="utf-8")
    logger.info("Updated website data: %s", config.WEBSITE_DATA_FILE)
