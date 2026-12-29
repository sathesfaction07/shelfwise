"""The four steps in order, as a stream of (event, details). The web page, the command line and
the AgentCore entry point all use this one."""
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass

from product_intelligence import config, store
from product_intelligence.agents.discovery import DiscoveryAgent
from product_intelligence.agents.price_rating import PriceRatingAgent
from product_intelligence.agents.recommendation import RecommendationAgent
from product_intelligence.agents.review import ReviewIntelligenceAgent
from product_intelligence.analysis.scoring import compute_score
from product_intelligence.observability.metrics import MetricsClient
from product_intelligence.providers.base import ProductDataProvider, ProviderError

Event = tuple[str, dict]


class BadSearchError(ValueError):
    """The search itself is wrong. The message says how to fix it."""


@dataclass(frozen=True)
class Search:
    product: str
    country: str = "US"
    window_days: int = 90
    min_rating: float | None = None
    max_price: float | None = None

    @classmethod
    def read(cls, data) -> "Search":
        """Check what someone typed or sent."""
        if not isinstance(data, dict):
            raise BadSearchError("Send the search as a JSON object")

        def number(name, label, low, high, default=None):
            value = data.get(name)
            if value in (None, ""):
                return default
            try:
                value = float(value)
            except (TypeError, ValueError):
                raise BadSearchError(f"{label} must be a number") from None
            if not low <= value <= high:  # also catches "nan"
                raise BadSearchError(f"{label} must be between {low:g} and {high:g}")
            return value

        product = str(data.get("product") or "").strip()
        if not product:
            raise BadSearchError("Say what kind of product to look for")
        if len(product) > 200:
            raise BadSearchError("The product name is too long (200 letters at most)")
        country = str(data.get("country") or "US").strip().upper()
        if country not in config.MARKETPLACES:
            raise BadSearchError(f"Unknown marketplace {country!r}. "
                            f"Choose one of {', '.join(config.MARKETPLACES)}")
        window = number("review_window_days", "The review window", 7, 366,
                        config.REVIEW_WINDOW_DAYS)
        if window != int(window):
            raise BadSearchError("The review window must be a whole number of days")
        return cls(product, country, int(window),
                   number("min_rating", "The minimum rating", 0, 5),
                   number("max_price", "The maximum price", 0, 1e9))


def make_provider(progress: Callable[[dict], None] | None = None) -> ProductDataProvider:
    if config.DATA_SOURCE == "sample":
        from product_intelligence.providers.sample import SampleProvider
        return SampleProvider()
    from product_intelligence.providers.amazon import AmazonProvider
    return AmazonProvider(progress=progress)


def run(search: Search, provider: ProductDataProvider | None = None,
        progress: Callable[[dict], None] | None = None) -> Iterator[Event]:
    """Run the search. The last event is always "done", with complete True or False."""
    remember = provider is None and config.DATA_SOURCE == "amazon"
    key = store.cache_key(asdict(search))
    if remember and (saved := store.cached_answer(key)):
        yield "say", _say("Shelfwise", f"This is today's saved answer (from {saved['saved_at']}). "
                                       "Nothing was fetched or spent again.")
        for event, details in saved["events"]:
            yield event, details
        yield "done", {"complete": True, "saved_answer": True}
        return

    kept: list[Event] = []
    without_ai = False
    provider = provider or make_provider(progress)
    try:
        for event, details in _steps(search, provider):
            if event in ("candidates", "left_out", "product_result", "recommendation"):
                kept.append((event, details))
            without_ai |= event == "warning"
            yield event, details
        # An answer that went wrong halfway is not saved, or it would be repeated all day.
        if remember and not without_ai:
            store.save_answer(key, {"events": kept})
        yield "done", {"complete": True, "saved_answer": False}
    except ProviderError as exc:
        yield "error", {"error": str(exc), "code": exc.code}
        yield "done", {"complete": False}
    finally:
        provider.close()


def _say(agent: str, message: str) -> dict:
    return {"agent": agent, "message": message}


def _steps(search: Search, provider: ProductDataProvider) -> Iterator[Event]:
    metrics = MetricsClient()
    yield "stage", {"stage": "discovery", "status": "active"}
    yield "say", _say("Discovery", f"Looking for “{search.product}” in {provider.name(search)}.")
    candidates, left_out = DiscoveryAgent(provider).find_candidates(
        search.product, search.country, search.window_days, search.min_rating, search.max_price)
    yield "left_out", {"products": left_out}
    if not candidates:
        reasons = "; ".join(f"{p['title']}: {p['reason']}" for p in left_out[:5])
        raise ProviderError("Nothing left to compare. " + (reasons or "No products were found."),
                            "nothing_left" if left_out else "nothing_found")
    yield "candidates", {"products": candidates}
    yield "say", _say("Discovery", f"{len(candidates)} to compare, {len(left_out)} left out.")
    yield "stage", {"stage": "discovery", "status": "done"}

    reviewer = ReviewIntelligenceAgent(provider, metrics)
    pricer = PriceRatingAgent(provider)
    evaluated = []
    yield "stage", {"stage": "review", "status": "active"}
    yield "stage", {"stage": "pricing", "status": "active"}
    for product in candidates:
        asin, title = product["asin"], product["title"]
        reviews = reviewer.analyze(asin, search.country, title, search.window_days)
        pricing = pricer.analyze(asin, search.country, reviews.pop("recent"), search.window_days)
        if reviews["read_error"]:
            yield "warning", {"message": f"{title}: {reviews['read_error']}"}
        if reviews["ai_error"]:
            yield "warning", {"message": f"{title}: summary written without AI. "
                                         f"{reviews['ai_error']}"}
        yield "say", _say("Review Intelligence", f"{title}: {reviews['summary']}")
        entry = {"product": product, "reviews": reviews, "pricing": pricing,
                 "scores": compute_score(product, reviews, pricing)}
        evaluated.append(entry)
        yield "product_result", entry
    yield "stage", {"stage": "review", "status": "done"}
    yield "stage", {"stage": "pricing", "status": "done"}

    yield "stage", {"stage": "recommendation", "status": "active"}
    answer = RecommendationAgent(metrics).recommend(evaluated)
    if answer["ai_error"]:
        yield "warning", {"message": f"Explanation written without AI. {answer['ai_error']}"}
    yield "recommendation", answer
    yield "stage", {"stage": "recommendation", "status": "done"}


def collect(search: Search, provider: ProductDataProvider | None = None) -> dict:
    """Run the search and return everything at once."""
    result = {"search": asdict(search), "data": config.DATA_SOURCE, "ai": config.AI_MODE,
              "left_out": [], "products": [], "recommendation": None, "warnings": [],
              "error": None, "complete": False}
    for event, details in run(search, provider):
        if event == "product_result":
            result["products"].append(details)
        elif event == "left_out":
            result["left_out"] = details["products"]
        elif event == "recommendation":
            result["recommendation"] = details
        elif event == "warning":
            result["warnings"].append(details["message"])
        elif event == "error":
            result["error"] = details["error"]
        elif event == "done":
            result["complete"] = details["complete"]
    result["products"].sort(key=lambda e: -e["scores"]["overall_score"])
    return result
