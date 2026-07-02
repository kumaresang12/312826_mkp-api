import json
import logging
from datetime import datetime, timezone

from confluent_kafka import Producer

from config.config import (
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_SASL_MECHANISM,
    KAFKA_SASL_PASSWORD,
    KAFKA_SASL_USERNAME,
    KAFKA_SECURITY_PROTOCOL,
)


class KafkaLogHandler(logging.Handler):
    def __init__(self, topic: str):
        super().__init__()
        self.topic = topic
        self._producer = None
        self._init_producer()

    def _init_producer(self):
        if not KAFKA_BOOTSTRAP_SERVERS:
            return

        try:
            kafka_conf = {
                "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
                "linger.ms": 5,
            }

            if KAFKA_SECURITY_PROTOCOL:
                kafka_conf["security.protocol"] = KAFKA_SECURITY_PROTOCOL

            if KAFKA_SASL_MECHANISM:
                kafka_conf["sasl.mechanism"] = KAFKA_SASL_MECHANISM

            if KAFKA_SASL_USERNAME:
                kafka_conf["sasl.username"] = KAFKA_SASL_USERNAME

            if KAFKA_SASL_PASSWORD:
                kafka_conf["sasl.password"] = KAFKA_SASL_PASSWORD

            self._producer = Producer(kafka_conf)

        except Exception:
            self._producer = None

    def emit(self, record: logging.LogRecord):
        if not self._producer:
            return

        try:
            log_entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": self.format(record),
                "module": record.module,
                "function": record.funcName,
                "line": record.lineno,
            }

            self._producer.produce(
                topic=self.topic,
                value=json.dumps(log_entry).encode("utf-8"),
            )

            self._producer.poll(0)

        except Exception:
            self.handleError(record)

    def close(self):
        try:
            if self._producer:
                self._producer.flush(timeout=5)
        except Exception:
            pass

        super().close()
