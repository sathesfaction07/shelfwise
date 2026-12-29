"""Step 4. Recommendation: which one, and why?

The score picks the winner. An AI, if switched on, may only explain that choice in plainer words.
It can't change it.
"""
import json

from product_intelligence import config, llm
from product_intelligence.agents.checks import invented_numbers
from product_intelligence.analysis.scoring import CLOSE_CALL, verdict
from product_intelligence.observability.logging import log_event
from product_intelligence.observability.metrics import MetricsClient

SYSTEM = (
    "You explain a buying recommendation to a shopper who is new to all this. The choice is "
    "already made; do not argue for another product. Use only the facts given, and no number "
    "that is not in them. If facts are missing or the race is close, say so. Reply with only a "
    'JSON object: {"reason": "two or three short sentences"}.'
)
MISSING = {"review": "no recent reviews", "rating": "no star rating",
           "price": "no earlier price to compare with",
           "trend": "too few reviews to see if buyers are getting happier"}


def facts(entry: dict) -> tuple[list[str], list[str]]:
    """What speaks for and against a product, straight from the numbers."""
    reviews, pricing, scores = entry["reviews"], entry["pricing"], entry["scores"]
    good, bad = [], []
    count, positive = reviews["review_count"], reviews["positive_percentage"]
    if positive is not None:
        said = f"{positive:g}% of {count} recent review{'s' * (count != 1)} gave 4 or 5 stars"
        (good if positive >= 70 else bad).append(said)
        if count < 5:
            bad.append(f"only {count} recent review{'s' * (count != 1)}")
    change = pricing["price_change_percent"]
    if change is not None and abs(change) >= 1:
        side = "below" if change < 0 else "above"
        (good if change < 0 else bad).append(f"price is {abs(change):g}% {side} its usual price")
    trend = pricing["rating_change"]
    if trend is not None and abs(trend) >= 0.1:
        now, before = pricing["rating_now"], pricing["rating_before"]
        (good if trend > 0 else bad).append(
            f"newer reviews average {now:g} stars, older ones {before:g}")
    return good, bad + [MISSING[name] for name in scores["missing"]]


class RecommendationAgent:
    def __init__(self, metrics: MetricsClient | None = None):
        self.metrics = metrics

    def recommend(self, evaluated: list[dict]) -> dict:
        ranked = sorted(evaluated, key=lambda e: -e["scores"]["overall_score"])
        best = ranked[0]
        score = best["scores"]["overall_score"]
        good, bad = facts(best)
        word = verdict(best["scores"], best["reviews"])
        second = ranked[1] if len(ranked) > 1 else None
        close = second is not None and score - second["scores"]["overall_score"] < CLOSE_CALL
        reason = f"It has the highest score of the {len(ranked)} compared: {score:.2f} out of 1."
        if second is None:
            reason = f"It is the only product compared. It scores {score:.2f} out of 1."
        elif close:
            reason += (f" But {second['product']['title']} is almost level at "
                       f"{second['scores']['overall_score']:.2f}, so look at both.")
        if word == "weak":
            reason += " That is a low score, so you may want to keep looking."
        result = {"asin": best["product"]["asin"], "title": best["product"]["title"],
                  "verdict": word, "score": score, "close_call": close, "strengths": good,
                  "weaknesses": bad, "reason": reason, "source": "score", "ai_error": None}
        if config.AI_MODE != "off":
            try:
                result |= {"reason": self._explain(result, second), "source": "AI"}
            except (llm.LLMError, llm.BudgetExceededError) as exc:
                log_event("recommendation_without_ai", reason=str(exc))
                result["ai_error"] = str(exc)
        return result

    def _explain(self, result: dict, second: dict | None) -> str:
        told = {k: result[k] for k in ("title", "verdict", "score", "close_call", "strengths",
                                       "weaknesses")}
        if second:
            good, bad = facts(second)
            told["runner_up"] = {"title": second["product"]["title"], "strengths": good,
                                 "weaknesses": bad, "score": second["scores"]["overall_score"]}
        evidence = json.dumps(told, ensure_ascii=False)
        reason = llm.extract_json(llm.ask(evidence, SYSTEM, config.MODEL_ID, "recommendation",
                                          300, self.metrics)).get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise llm.LLMError("The answer has no reason")
        wrong = invented_numbers(reason, evidence)
        if wrong:
            raise llm.LLMError(f"The explanation has numbers that are not in the facts: {wrong}")
        return reason.strip()
