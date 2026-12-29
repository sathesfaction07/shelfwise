"""What the demo in the README shows: ranking by evidence, no made-up trends, a spending limit.

The products and reviews are invented. The sums are the real code, and no AI model is called.
From the repository: python docs/demo/run.py > docs/demo/run.json
"""

import json
import logging

from product_intelligence import config
from product_intelligence.agents.recommendation import compute_score
from product_intelligence.analysis.prices import analyze_price_history
from product_intelligence.analysis.ratings import rating_change
from product_intelligence.analysis.reviews import calculate_statistics
from product_intelligence.finops.budget import BudgetExceededError, _DailyBudget


def month(when: str, *ratings: int) -> list[dict]:
    return [{"date": f"{when}-10", "rating": r, "review_id": f"{when}{n}", "title": "", "text": ""}
            for n, r in enumerate(ratings)]


PRODUCTS = {
    "Headphones A": {
        "stars": 4.7,
        "prices": [("2026-10-01", 40.0), ("2026-11-01", 52.0)],
        "reviews": month("2026-10", 5, 5, 5, 4) + month("2026-11", 3, 4, 3, 4),
    },
    "Headphones B": {
        "stars": 4.4,
        "prices": [("2026-10-01", 60.0), ("2026-11-01", 48.0)],
        "reviews": month("2026-10", 4, 4, 5, 4) + month("2026-11", 5, 4, 5, 5),
    },
}


def look_at(product: dict) -> dict:
    prices = analyze_price_history([{"date": d, "price": p} for d, p in product["prices"]])
    ratings = rating_change(product["reviews"])
    reviews = calculate_statistics(product["reviews"])
    score = compute_score({"rating": product["stars"]}, reviews, {
        "price_change_percent": prices["price_change_percent"],
        "rating_change": ratings["rating_change"],
    })
    return {
        "stars": product["stars"],
        "price_change_percent": prices["price_change_percent"],
        "rating_change": ratings["rating_change"],
        "score": score["overall_score"],
    }


def spend_until_stopped(limit: float, each: float) -> dict:
    config.DAILY_COST_BUDGET_USD = limit
    budget = _DailyBudget()
    while True:
        try:
            budget.check()
        except BudgetExceededError as stopped:
            return {"searches_paid_for": budget.calls_today, "message": str(stopped)}
        budget.record(each)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    print(json.dumps({
        "products": {name: look_at(p) for name, p in PRODUCTS.items()},
        "new_product_prices": analyze_price_history([{"date": "2026-11-20", "price": 34.99}]),
        "budget": spend_until_stopped(limit=0.05, each=0.006),
    }, indent=1))
