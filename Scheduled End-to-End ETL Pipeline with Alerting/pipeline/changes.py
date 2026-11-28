"""Work out whether Ronaldo's goals or assists went up since the last run.

Why compare season-by-season instead of just comparing two totals?
The pipeline only fetches a few seasons (see SEASONS). If you add a season
to SEASONS, or a new season starts, the TOTAL jumps even though he didn't
score. To avoid false alerts we only compare rows (season + team +
competition) whose SEASON was also fetched last time. A season seen for the
first time becomes the baseline for future runs.
"""
import pandas as pd


def detect_changes(previous: list[dict], current: pd.DataFrame,
                   previous_at: str | None = None) -> dict:
    prev_seasons = {r["season"] for r in previous}
    prev = {(r["season"], r["team"], r["competition"]): r for r in previous}

    details, goals_diff, assists_diff = [], 0, 0
    for row in current.itertuples(index=False):
        if row.season not in prev_seasons:
            continue                       # new season to us -> baseline only
        old = prev.get((row.season, row.team, row.competition),
                       {"goals": 0, "assists": 0})
        g, a = row.goals - old["goals"], row.assists - old["assists"]
        if g or a:
            details.append({"season": int(row.season), "team": row.team,
                            "competition": row.competition,
                            "goals_diff": int(g), "assists_diff": int(a),
                            "goals_now": int(row.goals), "assists_now": int(row.assists)})
        goals_diff += g
        assists_diff += a

    goals_now, assists_now = int(current["goals"].sum()), int(current["assists"].sum())
    return {
        "goals_diff": int(goals_diff), "assists_diff": int(assists_diff),
        "goals_now": goals_now, "assists_now": assists_now,
        "goals_before": goals_now - int(goals_diff),
        "assists_before": assists_now - int(assists_diff),
        "new_seasons": sorted(int(s) for s in set(current["season"]) - prev_seasons),
        "details": details,
        "since": previous_at,
    }


def is_increase(change: dict) -> bool:
    return any(d["goals_diff"] > 0 or d["assists_diff"] > 0 for d in change["details"])
