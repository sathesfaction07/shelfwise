"""Sends counts to CloudWatch when AWS is in use. Never stops the program."""
from product_intelligence import config
from product_intelligence.aws import client as aws_client
from product_intelligence.observability.logging import log_error

NAMES = ("AgentInvocations", "AgentErrors", "InputTokens", "OutputTokens", "EstimatedLLMCost")


class MetricsClient:
    def __init__(self, enabled: bool | None = None):
        self.enabled = config.AI_MODE != "off" if enabled is None else enabled
        self._client = None

    def publish(self, agent: str, **values: float) -> None:
        """Send each value twice: once for the agent, once in total.

        CloudWatch treats these as separate series and never adds them up itself. The alarms in
        infrastructure/template.yaml watch the totals.
        """
        unknown = set(values) - set(NAMES)
        if unknown:
            raise ValueError(f"Unknown metric: {', '.join(sorted(unknown))}")
        if not self.enabled:
            return
        data = []
        for name, value in values.items():
            total = {"MetricName": name, "Value": value,
                     "Unit": "None" if name == "EstimatedLLMCost" else "Count"}
            data += [total, {**total, "Dimensions": [{"Name": "AgentName", "Value": agent}]}]
        try:
            self._client = self._client or aws_client("cloudwatch")
            self._client.put_metric_data(Namespace=config.METRICS_NAMESPACE, MetricData=data)
        except Exception as exc:  # noqa: BLE001 - counting must not stop the work it counts
            self.enabled = False
            log_error("metrics_switched_off", exc)
