"""Writes the invented offers and deliveries in examples/. No such suppliers exist."""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent

# supplier, price, shipping, days, minimum, certified, deliveries, chance late, faulty share
SUPPLIERS = [
    ("Alder Works", 18.40, 90, 10, 100, "yes", 34, 0.38, 0.030),
    ("Birch & Co", 19.90, 60, 12, 50, "yes", 41, 0.07, 0.008),
    ("Cedar Trade", 19.60, 120, 9, 200, "yes", 4, 0.10, 0.010),
    ("Dogwood", 17.20, 80, 30, 100, "yes", 22, 0.15, 0.015),
    ("Elder Supply", 17.90, 70, 11, 100, "no", 18, 0.20, 0.012),
]


def main() -> None:
    rng = random.Random(3)
    with (HERE / "offers.csv").open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["supplier", "price", "shipping", "days", "minimum", "certified"])
        out.writerows(s[:6] for s in SUPPLIERS)
    rows = []
    for name, *_, count, late, faulty in SUPPLIERS:
        for _ in range(count):
            promised = date(2025, 1, 6) + timedelta(rng.randrange(700))
            days = rng.randrange(1, 15) if rng.random() < late else -rng.randrange(3)
            units = rng.randrange(2, 13) * 50
            bad = sum(rng.random() < faulty for _ in range(units))
            rows.append([name, promised, promised + timedelta(days), units, bad])
    rows.sort(key=lambda r: r[1])
    with (HERE / "deliveries.csv").open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["supplier", "promised", "delivered", "units", "faulty"])
        out.writerows(rows)


if __name__ == "__main__":
    main()
