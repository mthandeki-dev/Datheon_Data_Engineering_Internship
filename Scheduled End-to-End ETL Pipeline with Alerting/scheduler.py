"""Daily pipeline scheduler.

Keeps running and fires pipeline.run once a day at the time set by
RUN_AT in .env (default 06:00).  An email alert is sent automatically
when Ronaldo's goals increase — see notify.py for the email logic.

Usage
-----
    python scheduler.py          # start the scheduler (runs forever)
    python scheduler.py --now    # run the pipeline once immediately, then exit
"""
import argparse
import logging
import sys
import time

import schedule

from pipeline import config
from pipeline.logging_setup import setup_logging
from pipeline.run import run_pipeline

logger = logging.getLogger("scheduler")


def main() -> None:
    setup_logging()

    parser = argparse.ArgumentParser(description="CR7 ETL daily scheduler")
    parser.add_argument(
        "--now", action="store_true",
        help="Run the pipeline once immediately and exit (skips the schedule)",
    )
    args = parser.parse_args()

    if args.now:
        logger.info("--now: running pipeline immediately")
        sys.exit(0 if run_pipeline() else 1)

    logger.info("Scheduler started — pipeline will run daily at %s", config.RUN_AT)
    logger.info("Alert email: %s", config.ALERT_TO)

    schedule.every().day.at(config.RUN_AT).do(run_pipeline)

    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    main()
