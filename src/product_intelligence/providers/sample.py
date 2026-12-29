"""The sample shop: invented products and invented reviews, so anyone can try Shelfwise for free."""
import json
import re
from datetime import timedelta
from functools import cache
from pathlib import Path

from product_intelligence import store
from product_intelligence.providers.base import ProductDataProvider, ProviderError


@cache
def _shelves() -> dict:
    text = Path(__file__).with_name("sample_shop.json").read_text(encoding="utf-8")
    return json.loads(text)["shelves"]


def shelf_names() -> list[str]:
    return list(_shelves())


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]+", text.lower())}


class SampleProvider(ProductDataProvider):
    def name(self, search) -> str:
        return "the sample shop, where every product and review is invented"

    def _products(self) -> list[dict]:
        return [p for shelf in _shelves().values() for p in shelf]

    def _find(self, asin: str) -> dict:
        return next(p for p in self._products() if p["asin"] == asin)

    @staticmethod
    def _day(days_ago: int) -> str:
        return (store.today() - timedelta(days=days_ago)).isoformat()

    def search_products(self, product: str, country: str, max_results: int) -> list[dict]:
        wanted = _words(product)
        shelf = max(_shelves(), key=lambda name: len(wanted & _words(name)))
        if not wanted & _words(shelf):
            raise ProviderError(
                f"The sample shop has no “{product}”. It only has: {', '.join(_shelves())}.",
                "not_in_sample_shop")
        hidden = ("reviews", "prices", "histogram")
        return [{k: v for k, v in p.items() if k not in hidden}
                for p in _shelves()[shelf]][:max_results]

    def get_reviews(self, asin: str, country: str) -> list[dict]:
        return [{"review_id": f"{asin}-{n}", "rating": stars, "title": "", "text": text,
                 "date": self._day(days_ago), "helpful_votes": 0}
                for n, (days_ago, stars, text) in enumerate(self._find(asin)["reviews"])]

    def get_price_history(self, asin: str, country: str) -> list[dict]:
        return [{"date": self._day(days_ago), "price": price}
                for days_ago, price in self._find(asin)["prices"]]

    def get_rating_histogram(self, asin: str) -> dict[int, int] | None:
        shares = self._find(asin).get("histogram")
        return {int(star): share for star, share in shares.items()} if shares else None
