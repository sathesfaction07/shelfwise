"""One line of JSON per event, on stderr."""
import json
import logging

_logger = logging.getLogger("product_intelligence")


def _emit(level: int, event: str, fields: dict) -> None:
    record = {"level": logging.getLevelName(level), "event": event, **fields}
    _logger.log(level, json.dumps(record, ensure_ascii=False, default=str))


def log_event(event: str, **fields) -> None:
    _emit(logging.INFO, event, fields)


def log_error(event: str, error: Exception, **fields) -> None:
    _emit(logging.ERROR, event,
          {"error_type": type(error).__name__, "error_message": str(error), **fields})


def start() -> None:
    """Show the log lines. Called by the web server, not by the command line."""
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    _logger.setLevel(logging.INFO)
