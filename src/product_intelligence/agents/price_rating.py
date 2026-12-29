"""Step 3. Price and Rating: is now a good time to buy, and is quality holding up? No AI."""
from product_intelligence.analysis.prices import analyze_price_history
from product_intelligence.analysis.ratings import rating_change
from product_intelligence.providers.base import ProductDataProvider


class PriceRatingAgent:
    def __init__(self, provider: ProductDataProvider):
        self.provider = provider

    def analyze(self, asin: str, country: str, recent_reviews: list[dict],
                window_days: int) -> dict:
        prices = analyze_price_history(self.provider.get_price_history(asin, country))
        return {**prices, **rating_change(recent_reviews, window_days)}
