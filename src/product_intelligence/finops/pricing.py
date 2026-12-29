"""What a call costs, from the price list in model_pricing.json."""
import json
from functools import cache
from pathlib import Path


class UnknownPriceError(ValueError):
    """No price is listed for this model, so its cost could not be limited."""


@cache
def _prices() -> dict:
    return json.loads(Path(__file__).with_name("model_pricing.json").read_text(encoding="utf-8"))


def cost(model_id: str, input_tokens: int, output_tokens: int) -> float:
    if model_id not in _prices():
        raise UnknownPriceError(
            f"No price is listed for the model {model_id!r}, so its spending can't be limited. "
            "Add it to src/product_intelligence/finops/model_pricing.json.")
    price = _prices()[model_id]
    return (input_tokens * price["input_per_million"]
            + output_tokens * price["output_per_million"]) / 1_000_000
