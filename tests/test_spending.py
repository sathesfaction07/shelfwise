import pytest
from botocore.exceptions import ClientError

from product_intelligence import aws, config, llm
from product_intelligence.finops import pricing
from product_intelligence.finops.budget import BudgetExceededError, DailyBudget, daily_budget
from product_intelligence.observability.metrics import MetricsClient

HAIKU = "us.anthropic.claude-haiku-5-5"


def ask(**changes):
    return llm.ask(**{"prompt": "hello", "system": "s", "model_id": HAIKU, "agent": "test",
                      "max_tokens": 100, **changes})


def busy(code="ThrottlingException"):
    return ClientError({"Error": {"Code": code, "Message": "no"}}, "Converse")


def test_the_limit_is_never_passed(monkeypatch):
    monkeypatch.setattr(config, "DAILY_COST_BUDGET_USD", 0.05)
    budget, paid = DailyBudget(), 0
    with pytest.raises(BudgetExceededError, match=r"\$0.05 reached"):
        while True:
            budget.check(0.006)
            budget.record(0.006, "a")
            paid += 1
    assert paid == 8 and budget.today()["spent"] <= 0.05  # the ninth would have made it 5.4 cents


def test_spending_survives_a_restart_and_starts_again_the_next_day(monkeypatch):
    from datetime import date
    DailyBudget().record(0.5, "a")
    assert DailyBudget().today()["spent"] == 0.5
    monkeypatch.setattr("product_intelligence.store.today", lambda: date(2099, 1, 1))
    assert DailyBudget().today()["spent"] == 0.0


def test_a_damaged_spending_file_stops_the_ai():
    config.STORE.mkdir(parents=True)
    (config.STORE / "spending.json").write_text("{oops", encoding="utf-8")
    with pytest.raises(BudgetExceededError, match="damaged"):
        DailyBudget().check(0.0)


def test_a_limit_of_zero_means_no_ai(monkeypatch, ai):
    fake = ai("hi")
    monkeypatch.setattr(config, "DAILY_COST_BUDGET_USD", 0.0)
    with pytest.raises(BudgetExceededError):
        ask()
    assert fake.asked == []


def test_a_model_without_a_price_is_refused_before_it_costs_anything(ai):
    fake = ai("hi")
    with pytest.raises(pricing.UnknownPriceError, match="can't be limited"):
        ask(model_id="us.anthropic.claude-brand-new")
    assert fake.asked == []


def test_a_call_is_paid_once_and_written_down(ai):
    fake = ai("hi", tokens=(1_000_000, 1_000_000))
    assert ask() == "hi"
    day = daily_budget.today()
    assert (day["spent"], day["calls"], day["by_agent"]) == (0.66, 1, {"test": 0.66})
    assert fake.asked[0]["additionalModelRequestFields"] == {"thinking": {"type": "disabled"}}
    assert "temperature" not in fake.asked[0]["inferenceConfig"]


def test_busy_is_tried_again_but_a_wrong_request_is_not(ai):
    fake = ai(busy(), busy(), "hi")
    assert ask() == "hi" and len(fake.asked) == 3
    fake = ai(busy("ValidationException"))
    with pytest.raises(llm.LLMError):
        ask()
    assert len(fake.asked) == 1 and daily_budget.today()["calls"] == 1


def test_a_timeout_counts_as_spent_and_is_not_repeated(ai):
    fake = ai(TimeoutError("no answer"))
    with pytest.raises(llm.LLMError, match="TimeoutError"):
        ask()
    assert len(fake.asked) == 1 and daily_budget.today()["spent"] > 0


@pytest.mark.parametrize("stop", ["max_tokens", "refusal", "guardrail_intervened"])
def test_a_cut_off_or_refused_answer_is_not_used_but_is_counted(ai, stop):
    ai("half an ans", stop=stop)
    with pytest.raises(llm.LLMError, match=stop):
        ask()
    assert daily_budget.today()["calls"] == 1


def test_json_is_found_inside_other_text():
    assert llm.extract_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}
    for bad in ("nothing", "{broken", "[1, 2]"):
        with pytest.raises(llm.LLMError):
            llm.extract_json(bad)


def test_default_models_have_a_price():
    assert pricing.cost(config.MODEL_ID, 1_000_000, 0) == pytest.approx(0.11)


def test_floci_uses_dummy_keys_and_never_real_aws(monkeypatch):
    monkeypatch.setattr(config, "AI_MODE", "floci")
    client = aws.client("bedrock-runtime")
    assert client.meta.endpoint_url == "http://localhost:4566"
    assert client._request_signer._credentials.access_key == "test"
    monkeypatch.setenv("AWS_ENDPOINT_URL_CLOUDWATCH", "http://localhost:4567")
    assert aws.client("cloudwatch").meta.endpoint_url == "http://localhost:4567"


def test_the_real_aws_client_accepts_our_request(monkeypatch):
    from botocore.stub import ANY, Stubber
    monkeypatch.setattr(config, "AI_MODE", "floci")
    client = aws.client("bedrock-runtime")
    monkeypatch.setattr(config, "AI_MODE", "aws")
    monkeypatch.setattr(llm, "aws_client", lambda service: client)
    with Stubber(client) as stub:
        stub.add_response("converse", {
            "output": {"message": {"role": "assistant", "content": [{"text": "hi"}]}},
            "stopReason": "end_turn", "metrics": {"latencyMs": 1},
            "usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2}},
            {"modelId": HAIKU, "messages": ANY, "system": ANY, "inferenceConfig": ANY,
             "additionalModelRequestFields": ANY})
        assert ask(metrics=MetricsClient(enabled=False)) == "hi"


def test_nothing_goes_to_aws_when_it_is_off():
    with pytest.raises(RuntimeError, match="switched off"):
        aws.client("cloudwatch")
    assert MetricsClient().enabled is False


def test_metrics_stop_after_one_failure(monkeypatch):
    tried = []

    def no_keys(service):
        tried.append(service)
        raise RuntimeError("no keys")

    monkeypatch.setattr("product_intelligence.observability.metrics.aws_client", no_keys)
    metrics = MetricsClient(enabled=True)
    metrics.publish("a", AgentErrors=1)
    metrics.publish("a", AgentErrors=1)
    assert len(tried) == 1
    with pytest.raises(ValueError, match="Unknown metric"):
        metrics.publish("a", Oops=1)
