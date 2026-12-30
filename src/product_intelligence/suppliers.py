"""Which supplier should we buy from, and can we defend the choice?

The cheapest offer is often not the cheapest supplier: late and faulty deliveries cost money too.
So everything is put into one unit, money for this order:

    price + shipping + days late x what a day costs you + faulty units x what one costs you

There are no points and no weights to argue about. There are two costs, and only the buyer knows
them. The answer says how sure the past deliveries make it, and what would have to be different for
another supplier to be the better choice.
"""
import csv
import random
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

SHARED = 2.0
"""A supplier's own record is mixed with two deliveries' worth of everybody's. Three deliveries on
time don't make someone perfect, and a new supplier gets the average."""
DRAWS = 4000
SURE = 0.8
YES, NO = {"yes", "y", "true", "1"}, {"no", "n", "false", "0", ""}


class SupplierError(ValueError):
    """A file or number that can't be used, in words for the person who gave it."""


@dataclass(frozen=True)
class Offer:
    supplier: str
    price: float
    shipping: float
    days: float | None
    minimum: float | None
    extra: dict[str, str]


@dataclass(frozen=True)
class Delivery:
    supplier: str
    late: float
    """Days after the promised date. Early counts as 0: it saves you nothing."""
    units: float
    faulty: float


@dataclass(frozen=True)
class Needs:
    quantity: float
    late_day: float
    faulty_unit: float
    within: float | None = None
    must: tuple[str, ...] = ()


@dataclass
class Result:
    offer: Offer
    deliveries: list[Delivery]
    late: float = 0.0
    """Days late to expect."""
    faulty: float = 0.0
    """Share of faulty units to expect."""
    cost: float = 0.0
    low: float = 0.0
    high: float = 0.0
    best: float = 0.0
    """How often it is the cheapest, over everything the past deliveries allow."""

    @property
    def name(self) -> str:
        return self.offer.supplier


@dataclass
class Choice:
    needs: Needs
    results: list[Result]
    """Cheapest first."""
    out: list[tuple[str, str]]
    flips: list[str] = field(default_factory=list)

    @property
    def winner(self) -> Result:
        return self.results[0]

    @property
    def clear(self) -> bool:
        return self.winner.best >= SURE


# -- reading -------------------------------------------------------------------------------------


def _rows(path: Path, needed: Sequence[str]) -> list[tuple[str, dict[str, str]]]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")  # what Excel writes on Windows
    first = text.split("\n", 1)[0]
    reader = csv.DictReader(text.splitlines(),
                            delimiter=";" if first.count(";") > first.count(",") else ",")
    names = {(n or "").strip().lower(): n for n in reader.fieldnames or []}
    missing = [n for n in needed if n not in names]
    if missing:
        raise SupplierError(f"{path.name} needs the column(s) {', '.join(missing)}")
    return [(f"{path.name}, row {i}", {k: (row.get(n) or "").strip() for k, n in names.items()})
            for i, row in enumerate(reader, start=2) if any((v or "") for v in row.values())]


def _number(where: str, row: dict, name: str, default: float | None = None) -> float | None:
    text = row.get(name, "")
    if not text:
        if default is None and name in ("price", "units"):
            raise SupplierError(f"{where}: no {name}")
        return default
    try:
        value = float(text)
    except ValueError:
        value = -1.0
    if not 0 <= value < 1e12:
        raise SupplierError(f"{where}: {name} is {text!r}, not a number like 12.50")
    return value


def _day(where: str, row: dict, name: str) -> date:
    try:
        return date.fromisoformat(row[name])
    except ValueError:
        raise SupplierError(f"{where}: {name} is {row[name]!r}, not a date like 2026-03-31"
                            ) from None


def read_offers(path: Path) -> list[Offer]:
    offers = []
    known = {"supplier", "price", "shipping", "days", "minimum"}
    for where, row in _rows(path, ["supplier", "price"]):
        if not row["supplier"]:
            raise SupplierError(f"{where}: no supplier")
        if any(o.supplier == row["supplier"] for o in offers):
            raise SupplierError(f"{where}: {row['supplier']} has two offers")
        offers.append(Offer(row["supplier"], _number(where, row, "price"),
                            _number(where, row, "shipping", 0.0), _number(where, row, "days"),
                            _number(where, row, "minimum"),
                            {k: v for k, v in row.items() if k not in known}))
    if not offers:
        raise SupplierError(f"{path.name}: no offers")
    return offers


def read_deliveries(path: Path) -> list[Delivery]:
    out = []
    for where, row in _rows(path, ["supplier", "promised", "delivered", "units", "faulty"]):
        units, faulty = _number(where, row, "units"), _number(where, row, "faulty", 0.0)
        if units <= 0 or faulty > units:
            raise SupplierError(f"{where}: {faulty:g} faulty of {units:g} units")
        late = (_day(where, row, "delivered") - _day(where, row, "promised")).days
        out.append(Delivery(row["supplier"], max(0, late), units, faulty))
    return out


# -- deciding ------------------------------------------------------------------------------------


def _why_not(offer: Offer, needs: Needs) -> str:
    if offer.minimum is not None and offer.minimum > needs.quantity:
        return f"sells {offer.minimum:g} or more, and you need {needs.quantity:g}"
    if needs.within is not None and offer.days is None:
        return "doesn't say how fast it delivers"
    if needs.within is not None and offer.days > needs.within:
        return f"needs {offer.days:g} days, and you have {needs.within:g}"
    for name in needs.must:
        answer = offer.extra.get(name.lower())
        if answer is None:
            raise SupplierError(f"the offers have no column {name!r}")
        if answer.lower() not in YES | NO:
            raise SupplierError(f"{offer.supplier}: {name} is {answer!r}, not yes or no")
        if answer.lower() in NO:
            return f"not {name}"
    return ""


def _cost(offer: Offer, needs: Needs, late: float, faulty: float) -> float:
    return (needs.quantity * offer.price + offer.shipping + late * needs.late_day
            + needs.quantity * faulty * needs.faulty_unit)


def _expected(weighted: list[tuple[float, Delivery]]) -> tuple[float, float]:
    """Days late, and the faulty share, when the deliveries count with these weights."""
    total = sum(w for w, _ in weighted)
    units = sum(w * d.units for w, d in weighted)
    return (sum(w * d.late for w, d in weighted) / total,
            sum(w * d.faulty for w, d in weighted) / units)


def _weighted(own: list[Delivery], everyone: list[Delivery], draw: random.Random | None = None):
    """Each own delivery counts 1, everybody's together count SHARED. With `draw`, one of the
    many worlds in which these deliveries could have come about (a Bayesian bootstrap)."""
    share = SHARED / len(everyone)
    pairs = [(1.0, d) for d in own] + [(share, d) for d in everyone]
    if draw is None:
        return pairs
    return [(draw.gammavariate(w, 1.0) + 1e-300, d) for w, d in pairs]


def choose(offers: list[Offer], deliveries: list[Delivery], needs: Needs, seed: int = 1,
           draws: int = DRAWS) -> Choice:
    if not deliveries:
        raise SupplierError("there are no past deliveries at all, so only the prices can be "
                            "compared, and you don't need a program for that")
    out = [(o.supplier, why) for o in offers if (why := _why_not(o, needs))]
    left = [o for o in offers if o.supplier not in dict(out)]
    if not left:
        raise SupplierError("no offer meets what you need: "
                            + "; ".join(f"{name} {why}" for name, why in out))
    results = []
    for offer in left:
        own = [d for d in deliveries if d.supplier == offer.supplier]
        late, faulty = _expected(_weighted(own, deliveries))
        results.append(Result(offer, own, late, faulty, _cost(offer, needs, late, faulty)))
    rng = random.Random(seed)
    costs: list[list[float]] = [[] for _ in results]
    for _ in range(draws):
        for mine, r in zip(costs, results, strict=True):
            mine.append(_cost(r.offer, needs,
                              *_expected(_weighted(r.deliveries, deliveries, rng))))
    for world in zip(*costs, strict=True):
        results[min(range(len(world)), key=world.__getitem__)].best += 1 / draws
    for mine, r in zip(costs, results, strict=True):
        mine.sort()
        r.low, r.high = mine[draws // 20], mine[-draws // 20]
    results.sort(key=lambda r: r.cost)
    choice = Choice(needs, results, out)
    choice.flips = _flips(choice)
    return choice


def _flips(choice: Choice) -> list[str]:
    """What would have to be different for another supplier to be the better choice."""
    first, needs, found = choice.winner, choice.needs, []
    names = {"late_day": "a day late cost you", "faulty_unit": "a faulty unit cost you"}
    for name, words in names.items():
        now = getattr(needs, name)
        nearest: dict[str, tuple[float, str]] = {}
        for other in choice.results[1:]:
            gap = other.cost - first.cost
            slope = (other.late - first.late if name == "late_day"
                     else needs.quantity * (other.faulty - first.faulty))
            if abs(slope) < 1e-12:
                continue
            value = now - gap / slope
            side = "more" if value > now else "less"
            if value >= 0 and (side not in nearest
                               or abs(value - now) < abs(nearest[side][0] - now)):
                nearest[side] = (value, other.name)
        for side, (value, other) in sorted(nearest.items()):
            places = 0 if abs(value - now) >= 1 else 2
            found.append(f"{other}, if {words} {side} than {value:,.{places}f} instead of "
                         f"{now:,.{places}f}")
    if len(choice.results) > 1:
        second = choice.results[1]
        per_unit = (second.cost - first.cost) / needs.quantity
        found.append(f"{second.name}, if {first.name}'s price rose by more than {per_unit:,.2f} "
                     f"a unit ({per_unit / first.offer.price:.1%})" if first.offer.price else
                     f"{second.name}, if {first.name} asked more than {per_unit:,.2f} a unit")
    return found


# -- saying it -----------------------------------------------------------------------------------


def _record(r: Result) -> str:
    if not r.deliveries:
        return "no past deliveries, so it is given everybody's average"
    n = len(r.deliveries)
    late = sum(d.late > 0 for d in r.deliveries)
    units, faulty = sum(d.units for d in r.deliveries), sum(d.faulty for d in r.deliveries)
    return (f"{late} of {n} {'delivery' if n == 1 else 'deliveries'} late, "
            f"{faulty / units:.1%} of units faulty")


def answer(c: Choice) -> str:
    first = c.winner
    if len(c.results) == 1:
        return f"Buy from {first.name}. It is the only offer that meets what you need."
    if c.clear:
        return (f"Buy from {first.name}. Going by the past deliveries, it is the cheapest in the "
                f"end with {_chance(first.best)} certainty.")
    names = [r.name for r in sorted(c.results, key=lambda r: -r.best) if r.best >= 0.1]
    rivals = " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
    gap = c.results[1].cost - first.cost
    return (f"Too close to call between {rivals}. The past deliveries don't separate them, so "
            f"another reason may decide. On average {first.name} costs the least, by {gap:,.0f}.")


def _chance(share: float) -> str:
    return "over 99%" if share > 0.99 else f"{share:.0%}"


def _against(c: Choice) -> list[str]:
    """What someone who wanted another supplier will say, and it is true."""
    first, said = c.winner, []
    for r in c.results[1:]:
        better = []
        if r.offer.price < first.offer.price:
            better.append(f"asks {first.offer.price - r.offer.price:,.2f} less a unit")
        if r.late < first.late - 0.05:
            better.append("is more punctual")
        if r.faulty < first.faulty - 0.0005:
            better.append("has fewer faulty units")
        if r.offer.days is not None and first.offer.days is not None \
                and r.offer.days < first.offer.days:
            better.append(f"promises delivery {first.offer.days - r.offer.days:g} day(s) sooner")
        if better:
            said.append(f"{r.name} {', '.join(better)}")
    if len(first.deliveries) < 5:
        said.append(f"{first.name} has only {len(first.deliveries)} past deliveries here")
    return said


def as_text(c: Choice) -> str:
    n = c.needs
    wide = max(10, *(len(r.name) for r in c.results)) + 2
    lines = [answer(c), "", f"What {n.quantity:g} units really cost",
             f"{'':<{wide}}{'price':>10}{'late':>9}{'faulty':>9}{'in total':>11}   likely between"]
    for r in c.results:
        price = n.quantity * r.offer.price + r.offer.shipping
        lines.append(f"{r.name:<{wide}}{price:>10,.0f}{r.late * n.late_day:>9,.0f}"
                     f"{n.quantity * r.faulty * n.faulty_unit:>9,.0f}{r.cost:>11,.0f}   "
                     f"{r.low:,.0f} and {r.high:,.0f}")
    lines += ["", "What that is based on"]
    lines += [f"  {r.name}: {_record(r)}" for r in c.results]
    if c.out:
        lines += ["", "Left out"] + [f"  {name}: {why}" for name, why in c.out]
    if said := _against(c):
        lines += ["", f"What speaks against {c.winner.name}"] + [f"  {x}" for x in said]
    if c.flips:
        lines += ["", "Another supplier would be the better choice"]
        lines += [f"  {x}" for x in c.flips]
    return "\n".join(lines)


def as_paper(c: Choice, title: str = "") -> str:
    """One page that can be filed: what was decided, on what grounds, and what was assumed."""
    n = c.needs
    lines = [f"# {title or 'Supplier decision'}", "", f"**{answer(c)}**", "",
             "## What was asked for", "", f"- {n.quantity:g} units"]
    if n.within is not None:
        lines.append(f"- delivered within {n.within:g} days")
    lines += [f"- must be {name}" for name in n.must]
    lines += ["", "## What was assumed", "",
              f"- One day late costs us {n.late_day:,.2f}.",
              f"- One faulty unit costs us {n.faulty_unit:,.2f}, on top of its price.",
              f"- Each supplier's record is mixed with {SHARED:g} average deliveries, so that a "
              "few lucky ones don't decide.", "- The future is like the deliveries listed.", "",
              "## What it costs in the end", "",
              "| Supplier | Price and shipping | Late | Faulty | In total | Likely between | "
              "Cheapest |", "|:--|--:|--:|--:|--:|:--|--:|"]
    for r in c.results:
        price = n.quantity * r.offer.price + r.offer.shipping
        lines.append(f"| {r.name} | {price:,.0f} | {r.late * n.late_day:,.0f} | "
                     f"{n.quantity * r.faulty * n.faulty_unit:,.0f} | **{r.cost:,.0f}** | "
                     f"{r.low:,.0f} and {r.high:,.0f} | {_chance(r.best)} |")
    lines += ["", "\"Cheapest\" is how often a supplier comes out cheapest over everything the "
              "past deliveries allow.", "", "## Evidence", ""]
    lines += [f"- {r.name}: {_record(r)}" for r in c.results]
    if c.out:
        lines += ["", "## Left out", ""] + [f"- {name}: {why}" for name, why in c.out]
    said = _against(c)
    lines += ["", "## What speaks against it", ""]
    lines += [f"- {x}" for x in said] or ["- Nothing in these numbers."]
    if c.flips:
        lines += ["", "## When another supplier would be better", ""]
        lines += [f"- {x}" for x in c.flips]
    lines += ["", "## Not looked at", "", "- Whether a supplier is in financial trouble, treats "
              "people well, or could be replaced quickly.",
              "- The quality of what is not faulty.", "- What happens if everything comes from one "
              "supplier.", "", "Decided by: ____________________  Date: ____________", ""]
    return "\n".join(lines)
