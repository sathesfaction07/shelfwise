"""Checks the local Floci stand-in for AWS: one real search with the sample shop, and every
summary must come from the model behind Floci. See docs/FLOCI.md."""
import sys

from product_intelligence import config
from product_intelligence.pipeline import Search, collect


def main() -> int:
    if config.AI_MODE != "floci" or config.DATA_SOURCE != "sample":
        print("Set AWS_MODE=floci and DATA_SOURCE=sample first.")
        return 2
    result = collect(Search("wireless headphones"))
    written = [e["reviews"]["source"] for e in result["products"] if e["reviews"]["review_count"]]
    passed = (result["complete"] and set(written) == {"AI"}
              and result["recommendation"]["source"] == "AI")
    print(*result["warnings"], sep="\n")
    print("Passed: every text came from the local model." if passed
          else "Failed: some texts did not come from the local model.")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
