# services/logging/logger.py

import logging
import os
import sys

LOG_FILE = "auth_debug.log"

os.makedirs("logs", exist_ok=True)

logger = logging.getLogger("auth_logger")

if not logger.handlers:
    logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s"
    )

    file_handler = logging.FileHandler(f"logs/{LOG_FILE}")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    logger.propagate = False
