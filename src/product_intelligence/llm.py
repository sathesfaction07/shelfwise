"""The one place that calls an AI model, on Amazon Bedrock or the local Floci stand-in."""
import json
import time

from product_intelligence import config
from product_intelligence.aws import client as aws_client
from product_intelligence.finops import pricing
from product_intelligence.finops.budget import BudgetExceededError, daily_budget
from product_intelligence.observability.logging import log_error, log_event
from product_intelligence.observability.metrics import MetricsClient

# Errors where trying again can help, and where the failed call was not billed.
TRY_AGAIN = {"ThrottlingException", "ServiceUnavailableException", "ModelNotReadyException"}


class LLMError(Exception):
    """No usable answer came back."""


def extract_json(text: str) -> dict:
    """The JSON object in an answer, even with a code fence or a sentence around it."""
    start, end = text.find("{"), text.rfind("}")
    try:
        found = json.loads(text[start:end + 1]) if start != -1 else None
    except json.JSONDecodeError:
        found = None
    if not isinstance(found, dict):
        raise LLMError(f"The answer was not in the expected form: {text[:80]!r}")
    return found


def ask(prompt: str, system: str, model_id: str, agent: str, max_tokens: int = 500,
        metrics: MetricsClient | None = None) -> str:
    """Ask once (up to three tries if AWS is busy) and return the text of the answer."""
    metrics = metrics or MetricsClient()
    # A letter can be a whole token in some languages, so this is on the high side on purpose.
    most = pricing.cost(model_id, len((system + prompt).encode()) // 2, max_tokens)
    request = {"modelId": model_id, "system": [{"text": system}],
               "messages": [{"role": "user", "content": [{"text": prompt}]}],
               "inferenceConfig": {"maxTokens": max_tokens}}
    if "claude-haiku-5-5" in model_id and config.AI_MODE == "aws":
        # Its thinking is on by default and would use up max_tokens before the answer.
        request["additionalModelRequestFields"] = {"thinking": {"type": "disabled"}}
    client = aws_client("bedrock-runtime")
    tries = 3 if config.AI_MODE == "aws" else 1
    for attempt in range(1, tries + 1):
        daily_budget.check(most)
        try:
            answer = client.converse(**request)
            break
        except Exception as exc:  # noqa: BLE001 - every failure becomes an LLMError below
            code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            if not code:
                # No reply at all, such as a timeout. AWS may still bill it, so count the most.
                daily_budget.record(most, agent)
            log_error("ai_call_failed", exc, agent=agent, attempt=attempt)
            metrics.publish(agent, AgentErrors=1)
            if code not in TRY_AGAIN or attempt == tries:
                raise LLMError(f"{type(exc).__name__}: {exc}") from exc
            time.sleep(attempt)

    used = answer.get("usage", {})
    tokens_in, tokens_out = used.get("inputTokens", 0), used.get("outputTokens", 0)
    spent = pricing.cost(model_id, tokens_in, tokens_out)
    daily_budget.record(spent, agent)
    metrics.publish(agent, AgentInvocations=1, InputTokens=tokens_in, OutputTokens=tokens_out,
                    EstimatedLLMCost=spent)
    log_event("ai_call", agent=agent, model=model_id, tokens_in=tokens_in, tokens_out=tokens_out,
              cost_usd=round(spent, 6))
    if answer.get("stopReason") not in ("end_turn", "stop_sequence"):
        raise LLMError(f"The model stopped early ({answer.get('stopReason')})")
    text = "".join(b.get("text", "") for b in answer["output"]["message"]["content"])
    if not text.strip():
        raise LLMError("The model sent an empty answer")
    return text


__all__ = ["BudgetExceededError", "LLMError", "ask", "extract_json"]
