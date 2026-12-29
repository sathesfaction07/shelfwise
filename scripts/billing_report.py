"""What AWS really charged for Bedrock, to compare with this program's own estimate (/budget).

AWS charges about $0.01 for each time you run this. The figures lag by up to a day. Usage:
  python scripts/billing_report.py --days 7
"""
import argparse
from datetime import timedelta

from product_intelligence import config, store

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--days", type=int, default=7)


def bedrock_costs(days: list[dict]) -> dict[str, float]:
    """Cost per day. Claude is billed under names like "Claude Haiku 5.5 (Amazon Bedrock
    Edition)", not under "Amazon Bedrock", so every service with Bedrock in its name counts."""
    return {day["TimePeriod"]["Start"]: sum(
        float(g["Metrics"]["UnblendedCost"]["Amount"]) for g in day["Groups"]
        if "bedrock" in g["Keys"][0].lower()) for day in days}


def main(argv: list[str] | None = None) -> None:
    args = parser.parse_args(argv)
    if config.AI_MODE != "aws":
        parser.error("set AWS_MODE=aws first; nothing else is billed by AWS")
    import boto3

    end = store.today()
    answer = boto3.client("ce", region_name="us-east-1").get_cost_and_usage(
        TimePeriod={"Start": (end - timedelta(days=args.days)).isoformat(),
                    "End": end.isoformat()},
        Granularity="DAILY", Metrics=["UnblendedCost"],
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}])
    costs = bedrock_costs(answer["ResultsByTime"])
    for day, cost in costs.items():
        print(f"{day}  ${cost:.4f}")
    print(f"Total       ${sum(costs.values()):.4f}")


if __name__ == "__main__":
    main()
