"""The command line: python -m product_intelligence "wireless headphones" """
import argparse
import json
import sys
from pathlib import Path

from product_intelligence import config
from product_intelligence import suppliers as supply
from product_intelligence.observability import logging as events
from product_intelligence.pipeline import BadSearchError, Search, collect


def suppliers(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="shelfwise suppliers", description="Which supplier should we buy from, and can we "
        "defend the choice? Puts price, late deliveries and faulty units into one sum of money.")
    parser.add_argument("offers", type=Path, help="CSV: supplier, price, and if you have them "
                        "shipping, days, minimum and any yes/no column")
    parser.add_argument("deliveries", type=Path,
                        help="CSV of past ones: supplier, promised, delivered, units, faulty")
    parser.add_argument("--quantity", type=float, required=True, help="units you need")
    parser.add_argument("--late-day", type=float, required=True,
                        help="what one day late costs you. Only you know this")
    parser.add_argument("--faulty-unit", type=float, required=True,
                        help="what one faulty unit costs you, on top of its price")
    parser.add_argument("--within", type=float, help="days by which you need it")
    parser.add_argument("--must", action="append", default=[], metavar="COLUMN",
                        help="a yes/no column that must be yes. Can be given more than once")
    parser.add_argument("--title", default="", help="heading of the paper")
    parser.add_argument("-o", "--out", type=Path, help="write a one-page decision paper (.md)")
    args = parser.parse_args(argv)
    if not args.quantity > 0 or not (args.late_day >= 0 and args.faulty_unit >= 0):
        parser.error("the quantity must be above 0, and the costs can't be negative")
    try:
        needs = supply.Needs(args.quantity, args.late_day, args.faulty_unit, args.within,
                             tuple(args.must))
        choice = supply.choose(supply.read_offers(args.offers),
                               supply.read_deliveries(args.deliveries), needs)
        print(supply.as_text(choice))
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(supply.as_paper(choice, args.title), encoding="utf-8",
                                newline="\n")
            print(f"\nwrote {args.out}")
    except (OSError, supply.SupplierError) as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["suppliers"]:
        for stream in (sys.stdout, sys.stderr):
            stream.reconfigure(encoding="utf-8")
        return suppliers(argv[1:])
    parser = argparse.ArgumentParser(
        prog="shelfwise", description="Compare products on evidence and pick one. Uses an "
        "invented sample shop unless DATA_SOURCE=amazon is set. For choosing a supplier: "
        "shelfwise suppliers --help")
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
