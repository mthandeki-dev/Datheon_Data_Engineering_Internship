"""Runs the whole pipeline once: Extract -> Transform -> Load -> Alert.

    python -m pipeline.run

Exit code 0 = success, 1 = failure (useful for cron / Task Scheduler).
"""
import logging
import sys
import time
import traceback

from pipeline import config, load, notify
from pipeline.changes import detect_changes, is_increase
from pipeline.extract import extract_all
from pipeline.logging_setup import setup_logging
from pipeline.transform import transform

logger = logging.getLogger("pipeline.run")


def run_pipeline() -> bool:
    setup_logging()
    started = time.perf_counter()
    run_id = None
    logger.info("=" * 60)
    logger.info("Pipeline started")

    try:
        run_id = load.start_run()

        logger.info("[1/4] Extract")
        extracted = extract_all()

        logger.info("[2/4] Transform")
        transformed = transform(extracted)

        logger.info("[3/4] Load")
        previous, previous_at = load.get_previous_season_rows()   # BEFORE saving
        load.load_to_database(run_id, transformed)
        load.load_to_csv(transformed)
        load.load_season_files(transformed)

        logger.info("[4/4] Compare and alert")
        change = None
        if not previous:
            logger.info("First successful run: baseline saved (goals=%s, assists=%s). "
                        "Alerts start from the next run.",
                        transformed["totals"]["goals"], transformed["totals"]["assists"])
        else:
            change = detect_changes(previous, transformed["seasons"], previous_at)
            if change["new_seasons"]:
                logger.info("New season(s) %s saved as baseline (no alert for them)",
                            change["new_seasons"])
            if is_increase(change):
                logger.info("Increase detected: goals %+d, assists %+d",
                            change["goals_diff"], change["assists_diff"])
                notify.send_increase_alert(change, transformed)
            elif change["details"]:
                logger.warning("Numbers changed but did not go up (API correction?): %s",
                               change["details"])
            else:
                logger.info("No change since %s", previous_at)

        load.load_to_website(transformed, change)

        duration = time.perf_counter() - started
        load.finish_run(run_id, "success",
                        f"goals={transformed['totals']['goals']} "
                        f"assists={transformed['totals']['assists']}")
        if config.SEND_SUMMARY_EVERY_RUN:
            notify.send_summary(transformed, run_id, duration)
        logger.info("Pipeline finished OK in %.1fs (run %s)", duration, run_id)
        return True

    except Exception as exc:  # noqa: BLE001 - we want to catch everything here
        tb = traceback.format_exc()
        logger.error("Pipeline FAILED: %s\n%s", exc, tb)
        if run_id is not None:
            try:
                load.finish_run(run_id, "failed", f"{type(exc).__name__}: {exc}")
            except Exception:  # noqa: BLE001 - never hide the original error
                logger.exception("Could not record the failed run in the database")
        notify.send_failure_alert(exc, run_id, tb)
        return False


if __name__ == "__main__":
    sys.exit(0 if run_pipeline() else 1)
