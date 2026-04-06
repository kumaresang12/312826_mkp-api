# services/logging/logger.py

import logging
import os

LOG_FILE = "auth_debug.log"

# Ensure logs directory exists (optional)
os.makedirs("logs", exist_ok=True)

logger = logging.getLogger("auth_logger")

if not logger.handlers:
    logger.setLevel(logging.INFO)

    file_handler = logging.FileHandler(f"logs/{LOG_FILE}")
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s"
    )
    file_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
