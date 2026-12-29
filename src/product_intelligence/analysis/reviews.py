"""Counting and choosing reviews. Plain sums, no AI.

4 and 5 stars count as positive, 1 and 2 as negative, 3 as neither.
"""
from datetime import date, timedelta

from product_intelligence import config, store


def filter_recent(reviews: list[dict], window_days: int, today: date | None = None) -> list[dict]:
    """The reviews from the last `window_days` days. Undated reviews are left out."""
    today = today or store.today()
    first = today - timedelta(days=window_days)
    recent = []
    for review in reviews:
        try:
            written = date.fromisoformat(review["date"])
        except (ValueError, KeyError, TypeError):
            continue
        # One day ahead is allowed: the shop may be in a time zone where it is already tomorrow.
        if first <= written <= today + timedelta(days=1):
            recent.append(review)
    return recent


def deduplicate(reviews: list[dict]) -> list[dict]:
    """Drop repeats: the same ID or, for reviews without an ID, the same date, stars and words."""
    kept = {}
    for review in reviews:
        key = review.get("review_id") or (review.get("date"), review["rating"], review.get("text"))
        kept.setdefault(key, review)
    return list(kept.values())


def calculate_statistics(reviews: list[dict]) -> dict:
    total = len(reviews)
    share = lambda wanted: round(  # noqa: E731
        sum(r["rating"] in wanted for r in reviews) / total * 100, 1) if total else None
    return {
        "review_count": total,
        "rating_distribution": {str(n): sum(r["rating"] == n for r in reviews)
                                for n in range(1, 6)},
        "positive_percentage": share((4, 5)),
        "negative_percentage": share((1, 2)),
        "average_rating": round(sum(r["rating"] for r in reviews) / total, 2) if total else None,
    }


def sample_representative(reviews: list[dict], caps: dict[int, int] | None = None) -> dict:
    """The few reviews an AI may read: the most helpful ones of each star rating, cut to length."""
    caps = config.RATING_SAMPLE_CAPS if caps is None else caps

    def pick(*stars: int) -> list[dict]:
        chosen = []
        for star in stars:
            best = sorted((r for r in reviews if r["rating"] == star),
                          key=lambda r: (r.get("helpful_votes", 0), len(r.get("text", ""))),
                          reverse=True)
            chosen += [{**r, "text": r.get("text", "")[:config.REVIEW_EXCERPT_CHARS]}
                       for r in best[:caps.get(star, 0)]]
        return chosen

    return {"positive": pick(5, 4), "negative": pick(1, 2)}
