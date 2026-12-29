"""The score that decides the ranking. Plain sums, no AI."""
from product_intelligence import config

# Every product starts with this many undecided reviews. One lone 5-star review then can't beat
# hundreds of good ones, and the effect fades as real reviews come in.
UNDECIDED = 10
# Closer than this, the top two are too close to call.
CLOSE_CALL = 0.02


def _between(value: float, low: float, high: float) -> float:
    return max(0.0, min(1.0, (value - low) / (high - low)))


def _toward_middle(score: float, count: int) -> float:
    return (score * count + 0.5 * UNDECIDED) / (count + UNDECIDED)


def compute_score(product: dict, reviews: dict, pricing: dict) -> dict:
    """Four parts from 0 to 1 and their weighted total. A part without evidence counts as 0.5
    and is listed in `missing`."""
    parts, missing = {}, []

    def part(name: str, value: float | None):
        parts[name] = 0.5 if value is None else value
        if value is None:
            missing.append(name)

    positive, count = reviews.get("positive_percentage"), reviews.get("review_count", 0)
    part("review", None if positive is None else _toward_middle(positive / 100, count))
    stars = product.get("rating")
    # If the shop doesn't say how many people rated it, that rating gets half its weight.
    raters = product.get("review_count") or UNDECIDED
    part("rating", None if stars is None else _toward_middle(_between(stars, 1, 5), raters))
    change = pricing.get("price_change_percent")
    part("price", None if change is None else _between(-change, -30, 30))
    trend = pricing.get("rating_change")
    part("trend", None if trend is None else _between(trend, -1, 1))

    total = sum(parts[name] * weight for name, weight in config.SCORE_WEIGHTS.items())
    return {**{f"{name}_score": round(value, 3) for name, value in parts.items()},
            "overall_score": round(total, 3), "missing": missing}


def verdict(scores: dict, reviews: dict) -> str:
    """A word for the score. Thin evidence can never be more than "moderate"."""
    score = scores["overall_score"]
    if score < 0.5:
        return "weak"
    thin = reviews.get("review_count", 0) < 5 or len(scores["missing"]) > 1
    return "strong" if score >= 0.7 and not thin else "moderate"
