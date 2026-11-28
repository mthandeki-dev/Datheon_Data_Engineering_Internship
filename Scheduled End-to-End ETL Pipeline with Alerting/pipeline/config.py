"""Central settings for the CR7 ETL pipeline.

Every module imports its settings from here. Anything you might need to
change without touching code (keys, endpoints, email, schedule) is read
from the .env file.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# Project root = the folder that contains /pipeline
BASE_DIR = Path(__file__).resolve().parent.parent

# Load secrets and settings from .env into os.environ
load_dotenv(BASE_DIR / ".env")


def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# --- Data locations -------------------------------------------------------
RAW_DIR = BASE_DIR / "data" / "raw"
SCRAPER_CACHE_DIR = RAW_DIR / "scraper"      # daily cached HTML from ronaldostats.app
PROCESSED_DIR = BASE_DIR / "data" / "processed"

HONOURS_FILE = RAW_DIR / "honours.json"      # Ballon d'Ors and trophies (manual)
HISTORICAL_CSV = RAW_DIR / "goals_by_team.csv"  # career goal totals by foot/header

OUTPUT_CSV = PROCESSED_DIR / "cr7_summary.csv"
DATABASE_FILE = PROCESSED_DIR / "cr7.db"

WEBSITE_DIR = BASE_DIR / "website"
WEBSITE_DATA_FILE = WEBSITE_DIR / "data" / "data.js"   # the site reads this

# --- Web scraper ----------------------------------------------------------
SCRAPER_URL = "https://ronaldostats.app/"

# When true, reads from tests/sample_ronaldostats.html instead of fetching live.
USE_SAMPLE_DATA = _env_bool("USE_SAMPLE_DATA", False)
SAMPLE_DATA_FILE = BASE_DIR / "tests" / "sample_ronaldostats.html"

REQUEST_TIMEOUT = 20      # seconds to wait for the scrape request before giving up

# --- Email alerts ---------------------------------------------------------
EMAIL_ENABLED = _env_bool("EMAIL_ENABLED", True)
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")            # the Gmail address that sends
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")    # a Gmail App Password
ALERT_TO = os.getenv("ALERT_TO", "mthandekidev@gmail.com")

# true = also email a summary after every successful run, even with no change
SEND_SUMMARY_EVERY_RUN = _env_bool("SEND_SUMMARY_EVERY_RUN", False)

# --- Schedule -------------------------------------------------------------
RUN_AT = os.getenv("RUN_AT", "08:00")             # daily run time, 24h HH:MM

# --- Player ---------------------------------------------------------------
PLAYER_NAME = "Cristiano Ronaldo"

# --- Logs -----------------------------------------------------------------
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "pipeline.log"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# --- Shaping the final table ----------------------------------------------
FINAL_COLUMNS = [
    "team",
    "goals",
    "assists",
    "ballon_dors",
    "club_trophies",
    "country_trophies",
]

# Display order for teams (career order). Teams not listed go at the end.
TEAM_ORDER = ["Sporting CP", "Manchester United", "Real Madrid",
              "Juventus", "Al Nassr", "Portugal"]

# Different sources spell teams differently. Keys are "simplified" names
# (lowercase, no punctuation, no FC/CF), values are the name we use.
TEAM_ALIASES = {
    "sporting": "Sporting CP",
    "sporting cp": "Sporting CP",
    "sporting lisbon": "Sporting CP",
    "sporting clube de portugal": "Sporting CP",
    "manchester united": "Manchester United",
    "man united": "Manchester United",
    "man utd": "Manchester United",
    "real madrid": "Real Madrid",
    "juventus": "Juventus",
    "al nassr": "Al Nassr",
    "alnassr": "Al Nassr",
    "al nassr riyadh": "Al Nassr",
    "al-nassr": "Al Nassr",
    "portugal": "Portugal",
}
