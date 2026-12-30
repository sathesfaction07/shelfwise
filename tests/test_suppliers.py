"""`shelfwise suppliers`: the cheapest in the end, how sure that is, and what would change it."""
import random
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from product_intelligence.__main__ import main
from product_intelligence.suppliers import (
    SHARED,
    Delivery,
    Needs,
    Offer,
    SupplierError,
    answer,
    as_paper,
    choose,
    read_deliveries,
    read_offers,
)

EXAMPLES = Path(__file__).parents[1] / "examples"
OFFERS, DELIVERIES = EXAMPLES / "offers.csv", EXAMPLES / "deliveries.csv"
NEEDS = Needs(100, 50, 20)


def offer(name, price, shipping=0.0, days=None, minimum=None, **extra):
    return Offer(name, price, shipping, days, minimum, extra)


def past(name, count, late=0, faulty=0, units=100):
    return [Delivery(name, late, units, faulty) for _ in range(count)]


def test_the_cost_by_hand():
    """A: 20 deliveries of 100, 3 days late, 5 faulty. B: 20 perfect ones. With two average
    deliveries mixed in, A is (20*3 + 2*1.5) / 22 days late and (100 + 2*2.5) / 2200 faulty."""
    c = choose([offer("A", 10, 30), offer("B", 12)], past("A", 20, 3, 5) + past("B", 20), NEEDS)
    a = next(r for r in c.results if r.name == "A")
    assert SHARED == 2
    assert a.late == pytest.approx(63 / 22)
    assert a.faulty == pytest.approx(105 / 2200)
    assert a.cost == pytest.approx(1000 + 30 + 63 / 22 * 50 + 100 * 105 / 2200 * 20)
    assert c.winner.name == "B"


def test_a_few_lucky_deliveries_do_not_make_someone_perfect():
    c = choose([offer("old", 10), offer("lucky", 10)],
               past("old", 40, 1) + past("bad", 20, 10) + past("lucky", 1), NEEDS)
    assert c.winner.name == "old"
    assert not c.clear


def test_someone_new_gets_the_average():
    c = choose([offer("A", 10), offer("new", 9)], past("A", 10, 2), NEEDS)
    new = next(r for r in c.results if r.name == "new")
    assert new.late == pytest.approx(2)
    assert "no past deliveries" in as_paper(c)


def test_at_every_flip_the_other_really_takes_over():
    """200 random markets: just before the named value the choice stands, just after it doesn't."""
    rng, tried = random.Random(7), 0
    for _ in range(200):
        offers = [offer(f"S{k}", rng.uniform(9, 11)) for k in range(4)]
        rows = [Delivery(f"S{k}", rng.choice([0, 0, 0, 5]), 100, rng.randrange(6))
                for k in range(4) for _ in range(8)]
        needs = Needs(100, rng.uniform(5, 80), rng.uniform(5, 80))
        c = choose(offers, rows, needs, draws=20)
        for text in c.flips[:-1]:
            name = text.split(",")[0]
            which = "late_day" if "day late" in text else "faulty_unit"
            value = float(text.split(" than ")[1].split(" instead")[0].replace(",", ""))
            side = 1 if " more than " in text else -1
            for step, changed in ((-1.01, False), (1.01, True)):
                at = value + side * step
                if at < 0:
                    continue
                again = choose(offers, rows, replace(needs, **{which: at}), draws=20)
                if (at - getattr(needs, which)) * side > 0:
                    assert (again.winner.name != c.winner.name) is changed, text
                    if changed and again.results[0].cost < again.results[1].cost - 5:
                        assert again.winner.name == name
                    tried += 1
    assert tried > 300


def test_the_order_of_the_rows_and_another_offer_change_nothing():
    """With points relative to the best price, an extra offer can turn the order round."""
    offers, rows = read_offers(OFFERS), read_deliveries(DELIVERIES)
    needs = Needs(400, 150, 45)
    costs = {r.name: r.cost for r in choose(offers, rows, needs).results}
    fewer = choose(list(reversed(offers))[1:], rows, needs)
    assert {r.name: pytest.approx(costs[r.name]) for r in fewer.results} == {
        r.name: r.cost for r in fewer.results}


def test_what_you_need_comes_first():
    offers = [offer("slow", 1, days=30), offer("big", 1, minimum=500), offer("no", 1, green="no"),
              offer("silent", 1, green="yes"), offer("ok", 10, days=5, green="Yes")]
    needs = Needs(100, 1, 1, within=10, must=("green",))
    c = choose(offers, past("ok", 3), needs)
    assert dict(c.out) == {
        "slow": "needs 30 days, and you have 10", "big": "sells 500 or more, and you need 100",
        "no": "doesn't say how fast it delivers", "silent": "doesn't say how fast it delivers"}
    assert answer(c) == "Buy from ok. It is the only offer that meets what you need."
    assert "green" in dict(choose([replace(offers[2], days=1), offers[4]], past("ok", 3),
                                  needs).out)["no"]


def test_nothing_is_left():
    with pytest.raises(SupplierError, match="no offer meets"):
        choose([offer("slow", 1, days=30)], past("slow", 3), Needs(1, 1, 1, within=5))
    with pytest.raises(SupplierError, match="no past deliveries at all"):
        choose([offer("a", 1)], [], NEEDS)


@pytest.mark.parametrize(("offers", "says"), [
    ("supplier\nA\n", "column(s) price"), ("supplier,price\n", "no offers"),
    ("supplier,price\nA,cheap\n", "not a number"), ("supplier,price\nA,\n", "no price"),
    ("supplier,price\nA,-3\n", "not a number"), ("supplier,price\nA,1\nA,2\n", "two offers"),
    ("supplier,price\nA,nan\n", "not a number"), ("supplier,price\n,4\n", "no supplier"),
])
def test_bad_offers_are_one_sentence(tmp_path, capsys, offers, says):
    (tmp_path / "o.csv").write_text(offers)
    code = main(["suppliers", str(tmp_path / "o.csv"), str(DELIVERIES), "--quantity", "5",
                 "--late-day", "1", "--faulty-unit", "1"])
    assert code == 2 and says in capsys.readouterr().err


def test_bad_deliveries(tmp_path):
    head = "supplier,promised,delivered,units,faulty\n"
    for row, says in (("A,3 May,2026-05-03,5,0", "not a date"),
                      ("A,2026-05-03,2026-05-03,5,6", "6 faulty of 5")):
        (tmp_path / "d.csv").write_text(head + row + "\n")
        with pytest.raises(SupplierError, match=says):
            read_deliveries(tmp_path / "d.csv")


def test_the_command_and_its_paper(tmp_path, capsys):
    paper = tmp_path / "p" / "decision.md"
    code = main(["suppliers", str(OFFERS), str(DELIVERIES), "--quantity", "400", "--late-day",
                 "150", "--faulty-unit", "45", "--within", "14", "--must", "certified", "-o",
                 str(paper), "--title", "Packaging for spring"])
    said = capsys.readouterr().out
    assert code == 0
    assert "Dogwood: needs 30 days, and you have 14" in said
    assert "Elder Supply: not certified" in said
    assert paper.read_bytes() == (EXAMPLES / "decision.md").read_bytes()


def test_the_example_files_are_what_the_script_writes():
    before = OFFERS.read_bytes(), DELIVERIES.read_bytes()
    subprocess.run([sys.executable, str(EXAMPLES / "make.py")], check=True)
    assert before == (OFFERS.read_bytes(), DELIVERIES.read_bytes())
