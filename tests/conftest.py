import os

import pytest

# A developer's own .env must not decide what the tests do.
for _name in ("DATA_SOURCE", "AWS_MODE", "MODEL_ID", "MODEL_ID_REVIEWS", "AWS_ENDPOINT_URL",
              "METRICS_NAMESPACE", "DAILY_COST_BUDGET_USD", "MAX_PRODUCTS"):
    os.environ[_name] = ""

from product_intelligence import config, llm, store  # noqa: E402
from product_intelligence.providers.base import ProductDataProvider  # noqa: E402


@pytest.fixture(autouse=True)
def own_store(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STORE", tmp_path / "store")


def days_ago(n: int) -> str:
    from datetime import timedelta
    return (store.today() - timedelta(days=n)).isoformat()


def reviews(*items) -> list[dict]:
    """(days ago, stars, text) for each review."""
    return [{"review_id": f"R{n}", "rating": stars, "title": "", "text": text,
             "date": days_ago(ago), "helpful_votes": 0}
            for n, (ago, stars, text) in enumerate(items)]


def product(asin: str, **more) -> dict:
    return {"asin": asin, "title": f"Product {asin}", "price": 20.0, "currency": "$",
            "rating": 4.2, "review_count": 500, "monthly_purchases": None, **more}


class Shelf(ProductDataProvider):
    """A shop that holds exactly what a test puts in it."""

    def __init__(self, *products, reviews=None, shares=None):
        self.products, self.by_asin, self.shares = products, reviews or {}, shares or {}
        self.closed = False

    def name(self, search):
        return "the test shelf"

    def search_products(self, product, country, max_results):
        return list(self.products)[:max_results]

    def get_reviews(self, asin, country):
        found = self.by_asin.get(asin, [])
        if isinstance(found, Exception):
            raise found
        return found

    def get_price_history(self, asin, country):
        return []

    def get_rating_histogram(self, asin):
        return self.shares.get(asin)

    def close(self):
        self.closed = True


class FakeBedrock:
    """Answers like Bedrock's Converse, from a list of texts or errors."""

    def __init__(self, *answers, tokens=(1000, 100), stop="end_turn"):
        self.answers, self.tokens, self.stop, self.asked = list(answers), tokens, stop, []

    def converse(self, **request):
        self.asked.append(request)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return {"output": {"message": {"content": [{"text": answer}]}}, "stopReason": self.stop,
                "usage": {"inputTokens": self.tokens[0], "outputTokens": self.tokens[1]}}

    def put_metric_data(self, **request):
        pass


@pytest.fixture
def ai(monkeypatch):
    """Switch the AI on, answered by a FakeBedrock."""
    def use(*answers, **options):
        fake = FakeBedrock(*answers, **options)
        monkeypatch.setattr(config, "AI_MODE", "aws")
        monkeypatch.setattr(llm, "aws_client", lambda service: fake)
        monkeypatch.setattr("product_intelligence.observability.metrics.aws_client",
                            lambda service: fake)
        monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
        return fake
    return use
