"""Small JSON files under .cache/: today's answers, and the prices seen on earlier days."""
import json
import os
import statistics
import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from product_intelligence import config

_lock = threading.Lock()


def today() -> date:
    """The day in UTC, so the cache, the budget and the docs all mean the same day."""
    return datetime.now(UTC).date()


def read(path: Path, missing):
    """What the file holds, or `missing` if there is no file. A damaged file raises ValueError."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return missing


def write(path: Path, data) -> None:
    """Replace the file in one step, so a crash can't leave half of it behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def cache_key(search: dict) -> str:
    """The search and every setting that changes its answer, word for word."""
    settings = (config.DATA_SOURCE, config.AI_MODE, config.MODEL_ID, config.MODEL_ID_REVIEWS,
                config.MAX_PRODUCTS, config.DISCOVERY_POOL_SIZE, config.SCORE_WEIGHTS,
                config.DISCOVERY_MAX_NEGATIVE_PERCENT)
    words = " ".join(search["product"].lower().split())
    return json.dumps([{**search, "product": words}, settings], ensure_ascii=False, sort_keys=True)


def _answers(day: date) -> Path:
    return config.STORE / f"answers_{day.isoformat()}.json"


def cached_answer(key: str) -> dict | None:
    try:
        return read(_answers(today()), {}).get(key)
    except ValueError:
        return None


def save_answer(key: str, answer: dict) -> None:
    with _lock:
        path = _answers(today())
        try:
            answers = read(path, {})
        except ValueError:
            answers = {}
        answers[key] = {**answer, "saved_at": datetime.now(UTC).isoformat(timespec="minutes")}
        write(path, answers)
        for old in config.STORE.glob("answers_*.json"):
            if old != path:
                old.unlink(missing_ok=True)


def remember_price(asin: str, country: str, currency: str | None, price: float) -> list[dict]:
    """Note today's price and return every price seen for this product in this currency.

    Amazon shows only today's price, so a price history has to be collected day by day.
    """
    path = config.STORE / "prices.json"
    key = f"{country}|{asin}|{currency}"
    with _lock:
        try:
            book = read(path, {})
        except ValueError:
            return [{"date": today().isoformat(), "price": price}]
        oldest = (today() - timedelta(days=366)).isoformat()
        days = {d: p for d, p in book.get(key, {}).items() if d >= oldest}
        days[today().isoformat()] = price
        book[key] = days
        write(path, book)
    return [{"date": d, "price": p} for d, p in sorted(days.items())]


def usual(prices: list[float]) -> float:
    return round(statistics.median(prices), 2)
