"""What a source of products must offer. The agents know only this, never where data comes from."""
from abc import ABC, abstractmethod


class ProviderError(Exception):
    """The source could not answer. The message is written for the person searching."""

    def __init__(self, message: str, code: str = "source_error"):
        super().__init__(message)
        self.code = code


class PageUnreadableError(ProviderError):
    """One product's page could not be read. That is not the same as having no reviews."""


class ProductDataProvider(ABC):
    @abstractmethod
    def name(self, search) -> str:
        """Where this looks, in words."""

    @abstractmethod
    def search_products(self, product: str, country: str, max_results: int) -> list[dict]:
        """Products as {asin, title, price, currency, rating, review_count, monthly_purchases}.
        Anything unknown is None. Raises ProviderError if the search itself fails."""

    @abstractmethod
    def get_reviews(self, asin: str, country: str) -> list[dict]:
        """Reviews as {review_id, rating, title, text, date, helpful_votes}, with the date as
        YYYY-MM-DD or "". Raises PageUnreadableError if the page could not be read."""

    @abstractmethod
    def get_price_history(self, asin: str, country: str) -> list[dict]:
        """Prices seen so far as {date, price}."""

    def get_rating_histogram(self, asin: str) -> dict[int, int] | None:
        """The percentage of all buyers who gave each number of stars, if the source shows it."""
        return None

    def prefetch_reviews(self, asins: list[str], country: str) -> None:
        """Load several product pages at once, if the source can."""

    def close(self) -> None:
        """Free whatever is still open."""
