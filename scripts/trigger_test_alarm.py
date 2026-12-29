"""Sends one large number to CloudWatch, to see that an alarm really sends its e-mail.

Needs the stack from infrastructure/template.yaml and AWS_MODE=aws. Usage:
  python scripts/trigger_test_alarm.py AgentErrors 10
"""
import argparse

from product_intelligence import config
from product_intelligence.aws import client

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("metric", choices=["AgentErrors", "InputTokens", "EstimatedLLMCost"])
parser.add_argument("value", type=float)


def main(argv: list[str] | None = None) -> None:
    args = parser.parse_args(argv)
    if config.AI_MODE == "off":
        parser.error("set AWS_MODE=aws first")
    # No dimensions: the alarms watch the totals.
    client("cloudwatch").put_metric_data(
        Namespace=config.METRICS_NAMESPACE,
        MetricData=[{"MetricName": args.metric, "Value": args.value}])
    print(f"Sent {args.metric} = {args.value:g} to {config.METRICS_NAMESPACE}. "
          "The alarm should change within a few minutes, and the e-mail follows.")


if __name__ == "__main__":
    main()
