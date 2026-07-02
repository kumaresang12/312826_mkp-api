import logging
import sys

from config.config import KAFKA_MCP_LOGS_TOPIC
from services.logging.kafkaLogHandler import KafkaLogHandler


def _build_validator_logger():
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )

    kafka_handler = KafkaLogHandler(topic=KAFKA_MCP_LOGS_TOPIC)
    kafka_handler.setLevel(logging.DEBUG)
    kafka_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)
    console_handler.setFormatter(formatter)

    logger = logging.getLogger("marketplace_validator")

    if not logger.handlers:
        logger.setLevel(logging.DEBUG)
        logger.addHandler(kafka_handler)
        logger.addHandler(console_handler)
        logger.propagate = False

    return logger


validator_logger = _build_validator_logger()
