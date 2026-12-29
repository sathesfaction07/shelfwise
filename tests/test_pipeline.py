import json
import threading

import pytest

from product_intelligence import config, pipeline, web
from product_intelligence.__main__ import main
from product_intelligence.pipeline import BadSearchError, Search, collect, run
from product_intelligence.providers.base import PageUnreadableError, ProviderError
from product_intelligence.providers.sample import SampleProvider
from tests.conftest import Shelf, product, reviews

GOOD = {"A": reviews((40, 5, "Great"), (20, 5, "Great"), (5, 4, "Fine"))}


def test_the_sample_shop_shows_why_stars_alone_mislead():
    result = collect(Search("wireless headphones"))
    order = [e["product"]["title"] for e in result["products"]]
    assert result["complete"] and result["recommendation"]["title"] == order[0]
    assert order[0].startswith("Marlow")          # cheaper than usual and getting better
    assert order[-1].startswith("Halden")         # most stars, but newer buyers complain
    assert result["left_out"][0]["title"].startswith("BoomTown")  # sells most, 3 in 5 unhappy
    assert "Pico" not in order[0]                 # five stars from one buyer


@pytest.mark.parametrize("words", ["Kettles", "yoga mat", "  HEADPHONES "])
def test_sample_shop_finds_shelves(words):
    assert SampleProvider().search_products(words, "US", 8)


def test_sample_shop_says_what_it_has():
    result = collect(Search("bicycle"))
    assert not result["complete"] and "electric kettle" in result["error"]


@pytest.mark.parametrize(("data", "says"), [
    ({}, "Say what"), ([], "JSON object"), ({"product": "x" * 300}, "too long"),
    ({"product": "a", "country": "ZZ"}, "Unknown marketplace"),
    ({"product": "a", "min_rating": "lots"}, "must be a number"),
    ({"product": "a", "max_price": -1}, "between"), ({"product": "a", "max_price": "nan"}, "betw"),
    ({"product": "a", "review_window_days": 3}, "between 7 and 366"),
    ({"product": "a", "review_window_days": 9.5}, "whole number")])
def test_wrong_searches_are_explained(data, says):
    with pytest.raises(BadSearchError, match=says):
        Search.read(data)


def test_nothing_left_says_why_and_the_source_is_always_closed():
    shelf = Shelf(product("A", price=90.0))
    result = collect(Search("thing", max_price=10.0), shelf)
    assert "above your maximum" in result["error"] and shelf.closed
    assert "No products were found" in collect(Search("thing"), Shelf())["error"]


def test_a_failed_search_is_not_an_empty_one():
    class Broken(Shelf):
        def search_products(self, *args):
            raise ProviderError("The shop is closed", "closed")
    events = list(run(Search("thing"), Broken()))
    assert ("error", {"error": "The shop is closed", "code": "closed"}) in events
    assert events[-1] == ("done", {"complete": False})


def test_an_unreadable_page_gives_a_warning():
    shelf = Shelf(product("A"), reviews={"A": PageUnreadableError("did not load")})
    assert collect(Search("thing"), shelf)["warnings"] == ["Product A: did not load"]


@pytest.fixture
def live(monkeypatch):
    """Pretend the test shelf is the live source, which is the one that is cached."""
    opened = []

    def make(progress=None):
        opened.append(Shelf(product("A"), reviews=GOOD))
        return opened[-1]
    monkeypatch.setattr(config, "DATA_SOURCE", "amazon")
    monkeypatch.setattr(pipeline, "make_provider", make)
    return opened


def test_the_same_search_is_fetched_once_a_day(live):
    first, second = collect(Search("Red  Shoes", "JP")), collect(Search("red shoes", "JP"))
    assert len(live) == 1 and first["products"] == second["products"]


@pytest.mark.parametrize("other", [
    Search("自転車", "JP"), Search("c book", "JP"), Search("イヤホン", "US"),
    Search("イヤホン", "JP", window_days=30), Search("イヤホン", "JP", max_price=99.0)])
def test_different_searches_never_share_an_answer(live, other):
    collect(Search("イヤホン", "JP"))
    collect(Search("c++ book", "JP"))
    before = len(live)
    collect(other)
    assert len(live) == before + 1


def test_an_answer_without_the_wanted_ai_is_not_kept(live, ai):
    ai("not json")
    assert collect(Search("shoes"))["warnings"]
    collect(Search("shoes"))
    assert len(live) == 2


def test_a_used_up_budget_is_said_out_loud(ai, monkeypatch):
    fake = ai("unused")
    monkeypatch.setattr(config, "DAILY_COST_BUDGET_USD", 0.0)
    result = collect(Search("yoga mat"))
    assert result["complete"] and fake.asked == []
    assert all("budget" in w for w in result["warnings"]) and len(result["warnings"]) == 4


# The web page -----------------------------------------------------------------------------------

def post(**search):
    return web.app.test_client().post("/analyze", json=search)


def test_the_page_streams_a_whole_search():
    text = post(product="yoga mat").get_data(as_text=True)
    assert "event: recommendation" in text and "Fern Cork" in text
    assert text.endswith('event: done\ndata: {"complete": true, "saved_answer": false}\n\n')
    assert not web._one_at_a_time.locked()


def test_wrong_input_gets_a_sentence_not_a_crash():
    answer = post(product="yoga mat", min_rating="lots")
    assert answer.status_code == 400 and "must be a number" in answer.json["error"]
    assert web.app.test_client().post("/analyze", data="x").status_code == 400


def test_a_visitor_who_leaves_early_does_not_block_the_next_one(monkeypatch):
    finished = threading.Event()

    def steps(search, progress):
        yield "say", {}
        finished.set()
    monkeypatch.setattr(web, "run", steps)
    answer = post(product="a")
    answer.close()  # gone before reading a single line
    assert finished.wait(2) or not web._one_at_a_time.locked()
    for _ in range(100):
        if not web._one_at_a_time.locked():
            break
        threading.Event().wait(0.02)
    assert not web._one_at_a_time.locked()


def test_only_one_search_at_a_time_with_signs_of_life(monkeypatch):
    go_on = threading.Event()

    def slow(search, progress):
        progress({"search_pages": 1})
        go_on.wait(2)
        yield "done", {"complete": True}
    monkeypatch.setattr(web, "run", slow)
    monkeypatch.setattr(web, "HEARTBEAT_SECONDS", 0.01)
    first = post(product="a")
    assert post(product="b").status_code == 409
    threading.Timer(0.1, go_on.set).start()
    text = first.get_data(as_text=True)
    assert "event: heartbeat" in text and '"search_pages": 1' in text


def test_a_crash_ends_the_stream_without_showing_the_inside(monkeypatch):
    def crash(search, progress):
        raise RuntimeError("secret path")
        yield
    monkeypatch.setattr(web, "run", crash)
    text = post(product="a").get_data(as_text=True)
    assert "Something went wrong" in text and "secret path" not in text
    assert '"complete": false' in text


def test_settings_budget_and_page():
    client = web.app.test_client()
    told = client.get("/settings").json
    assert told["data"] == "sample" and told["ai"] == "off" and len(told["shelves"]) == 3
    assert client.get("/budget").json["spent"] == 0.0
    page = client.get("/").get_data(as_text=True)
    assert "http://" not in page and "https://" not in page  # works without the internet


# The command line -------------------------------------------------------------------------------

def test_command_line(capsys):
    assert main([]) == 0
    text = capsys.readouterr().out
    assert "every product and review is invented" in text and "Best choice: Marlow" in text
    assert main(["yoga mat", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["recommendation"]["verdict"] == "strong"
    assert main(["bicycle"]) == 1
    assert main(["yoga mat", "--days", "2"]) == 2


def test_agentcore_entry_point():
    pytest.importorskip("bedrock_agentcore")
    import importlib.util
    from pathlib import Path
    path = Path(__file__).parents[1] / "agentcore/runtime.py"
    spec = importlib.util.spec_from_file_location("runtime", path)
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    assert runtime.invoke({"product": "yoga mat"})["complete"]
    assert "Say what" in runtime.invoke({})["error"]
