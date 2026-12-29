"""Are the reviews getting better or worse? Plain sums, no AI."""
from datetime import date, timedelta

from product_intelligence import store

# With fewer reviews than this on either side, one unhappy buyer would look like a trend.
MIN_REVIEWS_EACH_HALF = 3


def rating_change(reviews: list[dict], window_days: int, today: date | None = None) -> dict:
    """Compare the average rating in the newer half of the window with the older half."""
    middle = ((today or store.today()) - timedelta(days=window_days / 2)).isoformat()
    older = [r["rating"] for r in reviews if r["date"] < middle]
    newer = [r["rating"] for r in reviews if r["date"] >= middle]
    known = min(len(older), len(newer)) >= MIN_REVIEWS_EACH_HALF
    before = round(sum(older) / len(older), 2) if known else None
    now = round(sum(newer) / len(newer), 2) if known else None
    return {"rating_before": before, "rating_now": now,
            "rating_change": round(now - before, 2) if known else None,
            "rating_trend_available": known}
