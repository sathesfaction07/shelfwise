"""Is today's price better or worse than usual? Plain sums, no AI."""
from datetime import date, timedelta

from product_intelligence import store


def analyze_price_history(history: list[dict], days: int = 90) -> dict:
    """Compare the newest price with the usual (middle) price of the days before it.

    With one price there is nothing to compare, so the trend is marked as not available.
    """
    seen = sorted(history, key=lambda p: p["date"])
    if not seen:
        return {"current_price": None, "usual_price": None, "price_change_percent": None,
                "prices_seen": 0, "trend_available": False}
    newest = seen[-1]
    since = (date.fromisoformat(newest["date"]) - timedelta(days=days)).isoformat()
    before = [p["price"] for p in seen if since <= p["date"] < newest["date"] and p["price"] > 0]
    usual = store.usual(before) if before else None
    return {
        "current_price": newest["price"],
        "usual_price": usual,
        "price_change_percent":
            round((newest["price"] - usual) / usual * 100, 1) if usual else None,
        "prices_seen": len(before) + 1,
        "trend_available": usual is not None,
    }
