"""Asks the Shelfwise that runs in AgentCore (see agentcore/runtime.py). Needs AWS_MODE=aws.

  python scripts/invoke_agent.py "yoga mat" --runtime-arn arn:aws:bedrock-agentcore:...
"""
import argparse
import json
import os
import uuid

from product_intelligence.aws import client

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("product")
parser.add_argument("--country", default="US")
parser.add_argument("--min-rating", type=float)
parser.add_argument("--max-price", type=float)
parser.add_argument("--runtime-arn", default=os.environ.get("AGENT_RUNTIME_ARN"))


def main(argv: list[str] | None = None) -> None:
    args = parser.parse_args(argv)
    if not args.runtime_arn:
        parser.error("give --runtime-arn, or set AGENT_RUNTIME_ARN")
    search = {"product": args.product, "country": args.country, "min_rating": args.min_rating,
              "max_price": args.max_price}
    answer = client("bedrock-agentcore").invoke_agent_runtime(
        agentRuntimeArn=args.runtime_arn, runtimeSessionId=str(uuid.uuid4()),
        contentType="application/json", payload=json.dumps(search).encode())
    print(json.dumps(json.loads(answer["response"].read()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
