"""Step 1. Discovery: which products are worth a closer look? No AI.

1. Trending: many bought last month, or several good recent reviews.
2. Best sellers: 4 stars or more, from many buyers.
3. Whatever is left.

Before that, products too many buyers disliked, and products outside the shopper's own limits,
are left out. Each one is listed with the reason.
"""
import math

from product_intelligence import config
from product_intelligence.analysis import reviews as counting
from product_intelligence.providers.base import PageUnreadableError, ProductDataProvider


class DiscoveryAgent:
    def __init__(self, provider: ProductDataProvider):
        self.provider = provider

    def find_candidates(self, product: str, country: str, window_days: int,
                        min_rating: float | None = None, max_price: float | None = None,
                        max_products: int | None = None) -> tuple[list[dict], list[dict]]:
        """The products to compare, and the ones left out with the reason."""
        pool = self.provider.search_products(product, country, config.DISCOVERY_POOL_SIZE)
        left_out, inside = [], []
        for item in pool:
            reason = self._outside_limits(item, country, min_rating, max_price)
            if reason:
                left_out.append({**item, "reason": reason})
            else:
                inside.append(item)

        self.provider.prefetch_reviews([p["asin"] for p in inside], country)
        tiers: dict[str, list] = {"trending": [], "best_seller": [], "other": []}
        for item in inside:
            stats = self._recent(item["asin"], country, window_days)
            disliked = self._disliked(item["asin"], stats)
            if disliked:
                left_out.append({**item, "reason": disliked})
                continue
            tier, order = self._tier(item, stats)
            tiers[tier].append((order, item))

        chosen = []
        for tier, items in tiers.items():
            for _, item in sorted(items, key=lambda pair: pair[0], reverse=True):
                chosen.append({**item, "tier": tier})
        limit = max_products or config.MAX_PRODUCTS
        left_out += [{**p, "reason": f"only the first {limit} are compared"}
                     for p in chosen[limit:]]
        return chosen[:limit], left_out

    @staticmethod
    def _outside_limits(item, country, min_rating, max_price) -> str | None:
        if min_rating is not None:
            if item.get("rating") is None:
                return "no star rating, so your minimum can't be checked"
            if item["rating"] < min_rating:
                return f"{item['rating']:g} stars, below your minimum of {min_rating:g}"
        if max_price is not None:
            local, shown = config.MARKETPLACES[country][1], item.get("currency")
            if item.get("price") is None:
                return "no price shown, so your maximum can't be checked"
            if shown and shown != local:
                return f"priced in {shown}, so your maximum in {local} can't be checked"
            if item["price"] > max_price:
                return f"{local}{item['price']:g}, above your maximum of {local}{max_price:g}"
        return None

    def _recent(self, asin: str, country: str, window_days: int) -> dict:
        try:
            found = self.provider.get_reviews(asin, country)
        except PageUnreadableError:
            found = []
        return counting.calculate_statistics(
            counting.filter_recent(counting.deduplicate(found), window_days))

    def _disliked(self, asin: str, stats: dict) -> str | None:
        """Why too many buyers were unhappy, going by the recent reviews or by everyone who ever
        rated it. Fewer than 3 recent reviews say too little to rule a product out."""
        most, count = config.DISCOVERY_MAX_NEGATIVE_PERCENT, stats["review_count"]
        if (count >= config.TRENDING_MIN_RECENT_REVIEWS
                and (share := stats["negative_percentage"]) >= most):
            return f"{share:g}% of {count} recent reviews gave 1 or 2 stars"
        every = self.provider.get_rating_histogram(asin) or {}
        if (share := every.get(1, 0) + every.get(2, 0)) >= most:
            return f"{share:g}% of all buyers gave 1 or 2 stars"
        return None

    @staticmethod
    def _tier(item: dict, stats: dict) -> tuple[str, tuple]:
        stars, bought = item.get("rating") or 0, item.get("monthly_purchases") or 0
        recent, average = stats["review_count"], stats["average_rating"] or 0
        if (bought >= config.TRENDING_MIN_MONTHLY_PURCHASES
                and stars >= config.TRENDING_MIN_AVG_RATING) or (
                recent >= config.TRENDING_MIN_RECENT_REVIEWS
                and average >= config.TRENDING_MIN_AVG_RATING):
            return "trending", (bought, recent, average)
        if stars >= config.BESTSELLER_MIN_RATING:
            return "best_seller", (stars * math.log10((item.get("review_count") or recent) + 1),)
        return "other", (stars,)
