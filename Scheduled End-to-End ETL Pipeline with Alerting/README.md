# CR7 · Scheduled End-to-End ETL Pipeline

> A fully automated data engineering pipeline that tracks Cristiano Ronaldo's
> career statistics in real time — scraping, transforming, storing, and
> visualising the data, with email alerts the moment his goal tally changes.

---

## Overview

This project was built as a data engineering internship showcase. It demonstrates
a production-style ETL pipeline with scheduling, alerting, persistent storage,
and a data-driven website — all running locally with zero paid services.

**What it does:**
- Scrapes Ronaldo's season-by-season stats from [ronaldostats.app](https://ronaldostats.app) every morning at **06:00**
- Cleans and transforms the data, merging it with manually curated honours data
- Loads results into a **SQLite database**, **CSV files**, and per-season **JSON files**
- Serves a **cinematic scroll website** that reads directly from the pipeline output
- Sends a **Gmail alert** to `mthandekidev@gmail.com` whenever his goal count increases

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        scheduler.py                             │
│              Fires pipeline daily at 06:00                      │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│  EXTRACT  ·  pipeline/extract.py                                 │
│                                                                  │
│  1. Scrape ronaldostats.app  →  season stats (HTML → DataFrame)  │
│  2. Read data/raw/honours.json  →  Ballon d'Ors + trophies       │
│  3. Read data/raw/goals_by_team.csv  →  historical fallback      │
│                                                                  │
│  HTML is cached daily to data/raw/scraper/ to avoid repeat hits  │
└──────────────────────────┬───────────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│  TRANSFORM  ·  pipeline/transform.py                             │
│                                                                  │
│  · Normalise team names via TEAM_ALIASES (config.py)             │
│  · Aggregate goals / assists / appearances per team              │
│  · Merge honours onto the team summary                           │
│  · Fill missing goals from historical CSV where needed           │
│  · Validate — fail loudly on bad data before anything is saved   │
└──────────────────────────┬───────────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│  LOAD  ·  pipeline/load.py                                       │
│                                                                  │
│  → SQLite (data/processed/cr7.db)                                │
│       runs · team_snapshots · season_stats · totals_history      │
│  → CSV  (data/processed/cr7_summary.csv + cr7_seasons.csv)       │
│  → Season JSON  (website/data/seasons/YYYY-YY.json per season)   │
│  → Website data  (website/data/data.js)                          │
└──────────────────────────┬───────────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│  ALERT  ·  pipeline/notify.py + pipeline/changes.py              │
│                                                                  │
│  Compare current season rows against the previous run.           │
│  If goals increased → send HTML email via Gmail SMTP.            │
│  On failure → send error email with traceback.                   │
└──────────────────────────────────────────────────────────────────┘
```

---

## Project Structure

```
├── pipeline/
│   ├── config.py          # All settings (paths, schedule, email, team aliases)
│   ├── extract.py         # Scraper + file readers
│   ├── transform.py       # Cleaning, merging, validation
│   ├── load.py            # SQLite, CSV, JSON, website writers
│   ├── changes.py         # Detects goal / assist increases between runs
│   ├── notify.py          # Gmail SMTP email alerts
│   ├── run.py             # Orchestrates one full pipeline run
│   ├── scheduler.py       # (root) Long-lived daily scheduler
│   └── logging_setup.py   # Rotating file + console logging
│
├── data/
│   ├── raw/
│   │   ├── honours.json         # Ballon d'Ors + trophies (manually maintained)
│   │   ├── goals_by_team.csv    # Career goal totals by foot / header (fallback)
│   │   └── scraper/             # Daily cached HTML from ronaldostats.app
│   └── processed/
│       ├── cr7.db               # SQLite database
│       ├── cr7_summary.csv      # Latest team-level summary
│       └── cr7_seasons.csv      # Latest season-level detail
│
├── website/
│   ├── index.html         # Cinematic scroll site
│   ├── app.js             # All frontend logic (reads window.CR7_DATA)
│   ├── styles.css         # Styling
│   ├── images/            # Player photography
│   ├── assets/            # Logo / icons
│   └── data/
│       ├── data.js              # Written by the pipeline on every run
│       └── seasons/             # Per-season JSON files (e.g. 2024-25.json)
│
├── logs/
│   └── pipeline.log       # Rotating log (1 MB × 5 backups)
│
├── tests/
│   └── sample_ronaldostats.html  # Offline HTML for USE_SAMPLE_DATA=true
│
├── scheduler.py           # Entry point for the daily scheduler
├── run_pipeline.bat       # Windows launcher (activates venv + starts scheduler)
├── requirements.txt
└── .env                   # Secrets and local settings (never committed)
```

---

## Data Sources

| Source | What it provides | How it's fetched |
|---|---|---|
| [ronaldostats.app](https://ronaldostats.app) | Goals, appearances per season, team, competition | HTML scrape (BeautifulSoup), cached daily |
| `data/raw/honours.json` | Ballon d'Ors, club trophies, country trophies | Manual reference file — edit when he wins something new |
| `data/raw/goals_by_team.csv` | Career goal totals broken down by foot / header | Historical fallback for clubs not covered by the scraper |

> **Note on assists:** ronaldostats.app does not publish assists. All assist
> values in the pipeline are sourced from the scraper and recorded as 0 until
> an alternative source is added.

---

## Setup

### Prerequisites
- Python 3.11+
- A Gmail account with **2-Step Verification** enabled (required for App Passwords)

### 1 · Clone and create a virtual environment

```bash
git clone <repo-url>
cd "Scheduled End-to-End ETL Pipeline with Alerting"

python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

pip install -r requirements.txt
```

### 2 · Configure `.env`

Copy `.env.example` to `.env` and fill in your values:

```env
# Web scraper
USE_SAMPLE_DATA=false          # set true to use local sample HTML (offline dev)

# Email alerts
SMTP_USER=you@gmail.com
SMTP_PASSWORD=xxxx xxxx xxxx xxxx   # Gmail App Password (not your account password)
ALERT_TO=you@gmail.com
EMAIL_ENABLED=true
SEND_SUMMARY_EVERY_RUN=false   # set true to email a summary after every run

# Schedule
RUN_AT=06:00                   # 24h HH:MM — when the pipeline fires each day
```

**Getting a Gmail App Password:**
1. Google Account → Security → 2-Step Verification (enable if not already on)
2. Search "App Passwords" → create one for Mail / Windows Computer
3. Paste the 16-character password into `SMTP_PASSWORD`

---

## Running the Pipeline

### Run once manually

```bash
python -m pipeline.run
```

### Start the daily scheduler (runs continuously)

```bash
python scheduler.py
```

The scheduler fires `run_pipeline()` every day at the time set by `RUN_AT` in
`.env`. It logs to both the console and `logs/pipeline.log`.

### Run immediately without waiting for the schedule

```bash
python scheduler.py --now
```

---

## Scheduling on Windows (Task Scheduler)

To have the scheduler start automatically at login, run the following in an
**Administrator PowerShell**:

```powershell
schtasks /Create /TN "CR7 ETL Scheduler" /TR "\"<full-path-to>\run_pipeline.bat\"" /SC ONLOGON /F
```

Replace `<full-path-to>` with the absolute path to the project folder.
`run_pipeline.bat` activates the venv and starts `scheduler.py` automatically.

---

## Email Alerts

Three types of email are sent:

| Trigger | Subject |
|---|---|
| Goals or assists increased | `⚽ Ronaldo update: +N goals` |
| Pipeline crashed | `❌ Ronaldo ETL failed: ExceptionType` |
| Every successful run *(opt-in)* | `✅ Ronaldo ETL run N: X goals, Y assists` |

Increase alerts include the specific season, team, and competition where the
change occurred, plus the full latest summary table.

---

## Website

Open `website/index.html` in any browser — no web server needed. The site reads
`website/data/data.js`, which is regenerated by the pipeline on every run.

**Sections:**

| # | Section | Content |
|---|---|---|
| 01 | The Numbers | Total goals, assists, appearances (animated count-up) |
| 02 | Career by Team | Horizontal scroll through each club and country |
| 03 | Season by Season | Per-competition goal / assist bars for any season |
| 04 | Ballon d'Or | Timeline of his five awards |
| 05 | Club Trophies | Grid of trophies per club |
| 06 | For Portugal | Country honours and international record |
| 07 | Still Counting | SVG line chart of goals across pipeline runs |

Per-season detail is also available in `website/data/seasons/YYYY-YY.json`
(e.g. `2024-25.json`), written fresh on every pipeline run.

---

## Database Schema

```sql
runs            -- one row per pipeline execution (status, timing)
team_snapshots  -- team-level summary stamped to each run
season_stats    -- per-season/team/competition rows stamped to each run
totals_history  -- goals + assists totals over time (powers the website chart)
```

---

## Logging

Logs are written to `logs/pipeline.log` with simultaneous console output.
The file rotates at **1 MB** and keeps **5 backups** so it never fills the disk.

Format: `YYYY-MM-DD HH:MM:SS | LEVEL | module | message`

---

## Configuration Reference

All settings live in `pipeline/config.py` and are overridable via `.env`.

| Setting | Default | Description |
|---|---|---|
| `USE_SAMPLE_DATA` | `false` | Use local HTML instead of live scrape |
| `SCRAPER_URL` | `https://ronaldostats.app/` | Scrape target |
| `RUN_AT` | `06:00` | Daily run time (24h HH:MM) |
| `EMAIL_ENABLED` | `true` | Master switch for all email alerts |
| `SEND_SUMMARY_EVERY_RUN` | `false` | Email a summary even when nothing changed |
| `LOG_LEVEL` | `INFO` | Python logging level |

---

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11+ |
| Scraping | `requests` + `BeautifulSoup4` |
| Data processing | `pandas` |
| Storage | SQLite (via `sqlite3`) + CSV + JSON |
| Scheduling | `schedule` library + Windows Task Scheduler |
| Alerting | `smtplib` (Gmail SMTP / TLS) |
| Environment | `python-dotenv` |
| Frontend | Vanilla HTML / CSS / JavaScript |

---

*Unofficial fan project · data-engineering internship showcase · Datheon*
