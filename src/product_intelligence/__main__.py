"""The command line: python -m product_intelligence "wireless headphones" """
import argparse
import json
import sys

from product_intelligence import config
from product_intelligence.observability import logging as events
from product_intelligence.pipeline import BadSearchError, Search, collect


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="shelfwise", description="Compare products on evidence and pick one. Uses an "
        "invented sample shop unless DATA_SOURCE=amazon is set.")
    parser.add_argument("product", nargs="?", default="wireless headphones",
                        help='what to look for (default: "wireless headphones")')
    parser.add_argument("--country", default="US", help="marketplace, such as US, UK or IN")
    parser.add_argument("--days", default=None, help="how many days of reviews to read (7 to 366)")
    parser.add_argument("--min-rating", default=None)
    parser.add_argument("--max-price", default=None)
    parser.add_argument("--json", action="store_true", help="print everything as JSON")
    parser.add_argument("--serve", action="store_true", help="open the web page instead")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    if args.serve:
        from product_intelligence.web import serve
        serve()
        return 0
    try:
        search = Search.read({"product": args.product, "country": args.country,
                              "review_window_days": args.days, "min_rating": args.min_rating,
                              "max_price": args.max_price})
    except BadSearchError as exc:
        print(exc, file=sys.stderr)
        return 2
    if config.DATA_SOURCE == "amazon":
        events.start()
    result = collect(search)
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else as_text(result))
    return 0 if result["complete"] else 1


def as_text(result: dict) -> str:
    lines = []
    if result["data"] == "sample":
        lines += ["Sample shop: every product and review is invented.", ""]
    best = result["recommendation"]
    if best:
        lines += [f"Best choice: {best['title']} ({best['verdict']}, {best['score']:.2f})",
                  best["reason"]]
        lines += [f"  + {s}" for s in best["strengths"]]
        lines += [f"  - {s}" for s in best["weaknesses"]] + [""]
    if best:
        lines.append(f"{'Score':<7}{'Price':<10}{'Stars':<13}{'Recent reviews':<18}Product")
    for entry in result["products"]:
        product, reviews = entry["product"], entry["reviews"]
        price = "?" if product["price"] is None else f"{product['currency']}{product['price']:g}"
        stars = "?" if product["rating"] is None else (
            f"{product['rating']:g} ({product['review_count'] or '?'})")
        good = reviews["positive_percentage"]
        said = "none" if good is None else f"{reviews['review_count']}, {good:g}% good"
        lines.append(f"{entry['scores']['overall_score']:<7.2f}{price:<10}{stars:<13}{said:<18}"
                     f"{product['title']}")
    if result["left_out"]:
        lines += ["", "Left out:"]
        lines += [f"  {p['title']}: {p['reason']}" for p in result["left_out"]]
    lines += [""] * bool(result["warnings"]) + [f"Note: {w}" for w in result["warnings"]]
    if result["error"]:
        lines.append(result["error"])
    return "\n".join(lines).rstrip()


if __name__ == "__main__":
    sys.exit(main())
