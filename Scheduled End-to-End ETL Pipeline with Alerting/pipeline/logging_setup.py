"""Logging: every module writes to the console AND logs/pipeline.log.

The log file rotates at 1 MB and keeps 5 old copies (pipeline.log.1 ...),
so a pipeline running every day never fills up the disk.
"""
import logging
from logging.handlers import RotatingFileHandler

from pipeline import config

FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-18s | %(message)s"


def setup_logging() -> None:
    root = logging.getLogger()
    if getattr(root, "_cr7_log_file", None) == config.LOG_FILE:
        return                                     # already set up: don't add handlers twice
    for handler in getattr(root, "_cr7_handlers", []):   # log file moved: replace handlers
        root.removeHandler(handler)
        handler.close()

    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    root.setLevel(config.LOG_LEVEL)
    formatter = logging.Formatter(FORMAT, datefmt="%Y-%m-%d %H:%M:%S")

    file_handler = RotatingFileHandler(config.LOG_FILE, maxBytes=1_000_000,
                                       backupCount=5, encoding="utf-8")
    file_handler.setFormatter(formatter)
    console = logging.StreamHandler()
    console.setFormatter(formatter)

    root.addHandler(file_handler)
    root.addHandler(console)
    logging.getLogger("urllib3").setLevel(logging.WARNING)  # quieter HTTP logs
    root._cr7_log_file = config.LOG_FILE
    root._cr7_handlers = [file_handler, console]
