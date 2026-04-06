# services/logging/logger.py

import logging
import os
import sys

LOG_FILE = "auth_debug.log"

# Ensure logs directory exists
os.makedirs("logs", exist_ok=True)

logger = logging.getLogger("auth_logger")

if not logger.handlers:
    logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s"
    )

    # ✅ File handler (all logs)
    file_handler = logging.FileHandler(f"logs/{LOG_FILE}")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    # ✅ Console handler (kubectl logs)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    # ✅ Attach handlers
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    # ❗ Prevent duplicate logs from root logger
    logger.propagate = False
