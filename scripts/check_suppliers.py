"""
Does `shelfwise suppliers` choose well, and is it as sure as it should be?

    python scripts/check_suppliers.py

Makes up markets where the truth is known. Each has three to five suppliers with their own habits,
and a history drawn from those habits. Then it compares three ways to choose by what the order
really costs on average.
"""
import random
import sys

from product_intelligence.suppliers import Delivery, Needs, Offer, choose


def unlike(rng: random.Random) -> tuple[float, float, float]:
    """(chance of being late, days late on average, share of faulty units)"""
    return rng.betavariate(1.2, 5), rng.uniform(2, 12), rng.betavariate(1, 60)


def alike(rng: random.Random) -> tuple[float, float, float]:
    return rng.uniform(0.12, 0.2), rng.uniform(5, 7), rng.uniform(0.01, 0.02)


def market(rng: random.Random, history: int, habits):
    """(offers, deliveries, true cost of each supplier)"""
    needs = Needs(400, rng.choice([20, 80, 200]), rng.choice([15, 45, 90]))
    offers, deliveries, truth = [], [], {}
    for k in range(rng.randint(3, 5)):
        name = f"S{k}"
        price = rng.uniform(17, 21)
        chance, days, faulty = habits(rng)
        for _ in range(max(1, round(rng.uniform(0.2, 1.8) * history))):
            late = rng.expovariate(1 / days) if rng.random() < chance else 0
            units = rng.randrange(1, 11) * 50
            bad = sum(rng.random() < faulty for _ in range(units))
            deliveries.append(Delivery(name, late, units, bad))
        offers.append(Offer(name, price, 0, None, None, {}))
        truth[name] = (400 * price + chance * days * needs.late_day
                       + 400 * faulty * needs.faulty_unit)
    return offers, deliveries, truth, needs


def compare(title: str, habits, runs: int, rng: random.Random) -> list[tuple[float, bool]]:
    print(f"{title:<26}{'lowest price':>14}{'own record only':>17}{'shelfwise':>11}")
    sure = []
    for history in (3, 10, 40):
        extra = [0.0, 0.0, 0.0]
        for _ in range(runs):
            offers, deliveries, truth, needs = market(rng, history, habits)
            best = min(truth.values())
            choice = choose(offers, deliveries, needs, seed=rng.randrange(10**9), draws=100)

            def record(o, rows=deliveries, n=needs):
                own = [d for d in rows if d.supplier == o.supplier]
                return (n.quantity * o.price + n.late_day * sum(d.late for d in own) / len(own)
                        + n.quantity * n.faulty_unit * sum(d.faulty for d in own)
                        / sum(d.units for d in own))

            picks = (min(offers, key=lambda o: o.price).supplier, min(offers, key=record).supplier,
                     choice.winner.name)
            for i, name in enumerate(picks):
                extra[i] += (truth[name] - best) / runs
            sure.append((choice.winner.best, truth[choice.winner.name] == best))
        print(f"  about {history:>2} deliveries each {extra[0]:>14,.0f}{extra[1]:>17,.0f}"
              f"{extra[2]:>11,.0f}")
    print()
    return sure


def main() -> None:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 5)
    print(f"{runs} made-up markets for each line. Shown: what the choice costs more than the "
          "supplier\nthat is really cheapest, for an order of about 8,000\n")
    sure = compare("Suppliers differ a lot", unlike, runs, rng)
    sure += compare("Suppliers are much alike", alike, runs, rng)
    print("When it says it is this sure, how often is its choice really the cheapest?")
    for low, high in ((0, 0.5), (0.5, 0.65), (0.65, 0.8), (0.8, 0.95), (0.95, 1.01)):
        group = [(p, ok) for p, ok in sure if low <= p < high]
        if group:
            print(f"  says {sum(p for p, _ in group) / len(group):>4.0%}: right "
                  f"{sum(ok for _, ok in group) / len(group):>4.0%}  ({len(group)} markets)")


if __name__ == "__main__":
    main()
