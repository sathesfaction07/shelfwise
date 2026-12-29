"""Every setting, read once from the environment (or a .env file)."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


class SettingError(ValueError):
    """A setting has a value the program can't work with."""


def _number(name: str, default, low=None, high=None):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = type(default)(raw)
    except ValueError:
        raise SettingError(f"{name} must be a number, not {raw!r}") from None
    if (low is not None and value < low) or (high is not None and value > high):
        raise SettingError(f"{name} must be between {low} and {high}, not {raw}")
    return value


def _choice(name: str, default: str, *allowed: str) -> str:
    value = (os.environ.get(name) or default).strip().lower()
    if value not in allowed:
        raise SettingError(f"{name} must be one of {', '.join(allowed)}, not {value!r}")
    return value


# Where products come from: the invented sample shop, or live Amazon pages.
DATA_SOURCE = _choice("DATA_SOURCE", "sample", "sample", "amazon")
# Who writes the summaries: nobody (off), Claude on Amazon Bedrock (aws), a local stand-in (floci).
AI_MODE = _choice("AWS_MODE", "off", "off", "aws", "floci")
# Today's answers, today's spending and the prices seen so far are kept here.
STORE = Path(os.environ.get("SHELFWISE_STORE") or ".cache")

REVIEW_WINDOW_DAYS = _number("REVIEW_WINDOW_DAYS", 90, 7, 366)
MAX_PRODUCTS = _number("MAX_PRODUCTS", 5, 1, 20)
DISCOVERY_POOL_SIZE = _number("DISCOVERY_POOL_SIZE", 8, 1, 40)

# How many reviews of each star rating the AI may read, and how much of each one.
RATING_SAMPLE_CAPS = {5: 10, 4: 5, 2: 5, 1: 10}
REVIEW_EXCERPT_CHARS = _number("REVIEW_EXCERPT_CHARS", 500, 50, 5000)

AWS_REGION = os.environ.get("AWS_REGION") or "us-east-1"
AWS_ENDPOINT_URL = os.environ.get("AWS_ENDPOINT_URL", "")
MODEL_ID = os.environ.get("MODEL_ID") or "us.anthropic.claude-haiku-5-5"
# Optional: a different model for the review summaries.
MODEL_ID_REVIEWS = os.environ.get("MODEL_ID_REVIEWS") or MODEL_ID
AI_TIMEOUT_SECONDS = _number("AI_TIMEOUT_SECONDS", 75, 1, 600)
DAILY_COST_BUDGET_USD = _number("DAILY_COST_BUDGET_USD", 1.0, 0.0, 10_000.0)
METRICS_NAMESPACE = os.environ.get("METRICS_NAMESPACE") or "Shelfwise"

# Which products are looked at first.
TRENDING_MIN_RECENT_REVIEWS = _number("TRENDING_MIN_RECENT_REVIEWS", 3, 1, 1000)
TRENDING_MIN_AVG_RATING = _number("TRENDING_MIN_AVG_RATING", 4.0, 1.0, 5.0)
TRENDING_MIN_MONTHLY_PURCHASES = _number("TRENDING_MIN_MONTHLY_PURCHASES", 100, 1, 10_000_000)
BESTSELLER_MIN_RATING = _number("BESTSELLER_MIN_RATING", 4.0, 1.0, 5.0)
# Products where this share of buyers gave 1 or 2 stars are left out.
DISCOVERY_MAX_NEGATIVE_PERCENT = _number("DISCOVERY_MAX_NEGATIVE_PERCENT", 30.0, 1.0, 100.0)

SCORE_WEIGHTS = {
    "review": _number("SCORE_WEIGHT_REVIEW", 0.35, 0.0, 1.0),
    "rating": _number("SCORE_WEIGHT_RATING", 0.25, 0.0, 1.0),
    "price": _number("SCORE_WEIGHT_PRICE", 0.20, 0.0, 1.0),
    "trend": _number("SCORE_WEIGHT_TREND", 0.20, 0.0, 1.0),
}
if abs(sum(SCORE_WEIGHTS.values()) - 1) > 1e-6:
    raise SettingError(f"The four SCORE_WEIGHT_ settings must add up to 1, not "
                       f"{sum(SCORE_WEIGHTS.values()):.2f}")

# Marketplace: web address and local currency.
MARKETPLACES = {
    "US": ("amazon.com", "$"), "CA": ("amazon.ca", "C$"), "MX": ("amazon.com.mx", "MX$"),
    "BR": ("amazon.com.br", "R$"), "CO": ("amazon.com.co", "COP"),
    "UK": ("amazon.co.uk", "£"), "DE": ("amazon.de", "€"), "FR": ("amazon.fr", "€"),
    "IT": ("amazon.it", "€"), "ES": ("amazon.es", "€"), "NL": ("amazon.nl", "€"),
    "SE": ("amazon.se", "kr"), "PL": ("amazon.pl", "zł"), "BE": ("amazon.com.be", "€"),
    "IE": ("amazon.ie", "€"), "TR": ("amazon.com.tr", "₺"),
    "AE": ("amazon.ae", "AED"), "SA": ("amazon.sa", "SAR"), "EG": ("amazon.eg", "EGP"),
    "ZA": ("amazon.co.za", "R"), "NG": ("amazon.com.ng", "₦"),
    "IN": ("amazon.in", "₹"), "JP": ("amazon.co.jp", "¥"), "SG": ("amazon.sg", "S$"),
    "AU": ("amazon.com.au", "A$"),
}
