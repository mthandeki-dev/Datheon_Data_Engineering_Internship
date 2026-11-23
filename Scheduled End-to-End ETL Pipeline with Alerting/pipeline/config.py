"""Central settings for the CR7 ETL pipeline.

Every other module imports its settings from here, so if you move a folder
or change a season list you only change it in one place.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# Project root = the folder that contains /pipeline
BASE_DIR = Path(__file__).resolve().parent.parent

# Load secrets (API key, email password) from cr7_etl/.env into os.environ
load_dotenv(BASE_DIR / ".env")

# --- Data locations -------------------------------------------------------
RAW_DIR = BASE_DIR / "data" / "raw"
API_RAW_DIR = RAW_DIR / "api"          # raw API responses are saved here
PROCESSED_DIR = BASE_DIR / "data" / "processed"

# Manual reference files (data no free API provides)
GOALS_FILE = RAW_DIR / "goals_by_team.csv"   # left foot / right foot / headers
HONOURS_FILE = RAW_DIR / "honours.json"      # Ballon d'Ors and trophies

OUTPUT_CSV = PROCESSED_DIR / "cr7_summary.csv"
DATABASE_FILE = PROCESSED_DIR / "cr7.db"

# --- API-Football ---------------------------------------------------------
API_BASE_URL = "https://v3.football.api-sports.io"
API_KEY = os.getenv("API_FOOTBALL_KEY", "")

# Cristiano Ronaldo's player id in API-Football.
# extract.py checks the name in the response, so a wrong id fails loudly.
PLAYER_ID = 874

# API seasons are named by the year they START (2024 = 2024-25 season).
# The free plan only covers recent seasons; any it refuses are logged and skipped.
SEASONS = [2022, 2023, 2024, 2025, 2026]

REQUEST_TIMEOUT = 15      # seconds to wait for the API before giving up
API_CALL_DELAY = 7        # seconds between calls (free plan: 10 calls/minute)

# Set USE_SAMPLE_DATA=true in .env to develop without spending API quota
USE_SAMPLE_DATA = os.getenv("USE_SAMPLE_DATA", "false").lower() == "true"
SAMPLE_API_FILE = BASE_DIR / "tests" / "sample_player_response.json"

# --- Logs -----------------------------------------------------------------
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "pipeline.log"

# Columns the final table must have, in this order
FINAL_COLUMNS = [
    "team",
    "left_foot",
    "right_foot",
    "headers",
    "ballon_dors",
    "club_trophies",
    "country_trophies",
]
