"""The template, the scripts and the program have to agree with each other."""
import importlib.util
from pathlib import Path

import pytest
import yaml

from product_intelligence import config
from product_intelligence.observability import metrics

ROOT = Path(__file__).parents[1]


class CloudFormation(yaml.SafeLoader):
    pass


CloudFormation.add_multi_constructor(
    "!", lambda loader, tag, node: loader.construct_scalar(node))


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Recorder:
    def __init__(self):
        self.sent = []

    def put_metric_data(self, Namespace, MetricData):  # noqa: N803 - AWS chose these names
        self.sent += [(Namespace, d["MetricName"], bool(d.get("Dimensions"))) for d in MetricData]


def test_every_alarm_watches_something_the_program_sends(monkeypatch):
    sent = Recorder()
    monkeypatch.setattr(metrics, "aws_client", lambda service: sent)
    metrics.MetricsClient(enabled=True).publish("a", **dict.fromkeys(metrics.NAMES, 1))
    template = yaml.load((ROOT / "infrastructure/template.yaml").read_text("utf-8"), CloudFormation)
    alarms = [r["Properties"] for r in template["Resources"].values()
              if r["Type"] == "AWS::CloudWatch::Alarm"]
    assert len(alarms) == 3
    for alarm in alarms:
        # CloudWatch treats a metric with and without dimensions as two different ones.
        assert (alarm["Namespace"], alarm["MetricName"], "Dimensions" in alarm) in sent.sent


def test_the_test_alarm_script_reaches_the_alarm(monkeypatch):
    sent, trigger = Recorder(), script("trigger_test_alarm")
    monkeypatch.setattr(config, "AI_MODE", "aws")
    monkeypatch.setattr(trigger, "client", lambda service: sent)
    trigger.main(["AgentErrors", "10"])
    assert sent.sent == [("Shelfwise", "AgentErrors", False)]


def test_scripts_refuse_to_run_without_aws():
    for name, words in (("trigger_test_alarm", ["AgentErrors", "1"]), ("billing_report", [])):
        with pytest.raises(SystemExit):
            script(name).main(words)
    assert script("check_floci").main() == 2


def test_claude_on_bedrock_is_part_of_the_bill():
    def group(name, amount):
        return {"Keys": [name], "Metrics": {"UnblendedCost": {"Amount": amount}}}
    day = {"TimePeriod": {"Start": "2026-12-01"}, "Groups": [
        group("Claude Haiku 5.5 (Amazon Bedrock Edition)", "0.25"), group("Amazon Bedrock", "0.05"),
        group("Amazon S3", "9")]}
    assert script("billing_report").bedrock_costs([day]) == {"2026-12-01": pytest.approx(0.30)}
