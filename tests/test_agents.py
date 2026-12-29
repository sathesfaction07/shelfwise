import json

import pytest

from product_intelligence import config
from product_intelligence.agents.checks import found_in, invented_numbers
from product_intelligence.agents.discovery import DiscoveryAgent
from product_intelligence.agents.recommendation import RecommendationAgent
from product_intelligence.agents.review import ReviewIntelligenceAgent
from product_intelligence.providers.base import PageUnreadableError
from tests.conftest import Shelf, product, reviews

GOOD = reviews((40, 5, "Great sound"), (20, 5, "Battery lasts"), (5, 4, "Fine sound"))


def pick(shelf, **limits):
    chosen, left_out = DiscoveryAgent(shelf).find_candidates("widget", "US", 90, **limits)
    return [(p["asin"], p["tier"]) for p in chosen], {p["asin"]: p["reason"] for p in left_out}


def test_trending_then_best_sellers_then_the_rest():
    shelf = Shelf(product("REST", rating=3.6), product("SMALL", rating=5.0, review_count=3),
                  product("BIG", rating=4.6, review_count=12000), product("HOT"),
                  product("SOLD", monthly_purchases=900), reviews={"HOT": GOOD})
    chosen, _ = pick(shelf)
    assert chosen == [("SOLD", "trending"), ("HOT", "trending"), ("BIG", "best_seller"),
                      ("SMALL", "best_seller"), ("REST", "other")]


def test_disliked_products_are_left_out_however_popular():
    angry = reviews((3, 1, "Broke"), (4, 1, "Broke"), (5, 5, "ok"))
    shelf = Shelf(product("A", monthly_purchases=9000), product("B"), product("C"),
                  reviews={"A": angry}, shares={"B": {1: 25, 2: 10}, "C": {1: 5, 2: 5}})
    chosen, left_out = pick(shelf)
    assert chosen == [("C", "best_seller")]
    assert left_out == {"A": "66.7% of 3 recent reviews gave 1 or 2 stars",
                        "B": "35% of all buyers gave 1 or 2 stars"}


def test_one_angry_review_is_not_enough_to_rule_a_product_out():
    chosen, _ = pick(Shelf(product("A"), reviews={"A": reviews((3, 1, "Late delivery"))}))
    assert chosen == [("A", "best_seller")]


def test_limits_apply_before_the_best_five_are_chosen_and_unknowns_do_not_pass():
    dear = [product(f"DEAR{n}", price=90.0, monthly_purchases=500) for n in range(5)]
    shelf = Shelf(*dear, product("CHEAP", price=10.0), product("NOPRICE", price=None),
                  product("EURO", price=9.0, currency="€"))
    chosen, left_out = pick(shelf, max_price=50.0)
    assert [asin for asin, _ in chosen] == ["CHEAP"]
    assert "no price" in left_out["NOPRICE"] and "priced in €" in left_out["EURO"]
    assert left_out["DEAR0"] == "$90, above your maximum of $50"
    assert "NOSTARS" in pick(Shelf(product("NOSTARS", rating=None)), min_rating=4.0)[1]


def describe(found, answer=None, **kwargs):
    return ReviewIntelligenceAgent(Shelf(reviews={"A": found})).analyze("A", "US", "Thing", 90)


def test_an_unreadable_page_is_not_reported_as_no_reviews():
    result = describe(PageUnreadableError("The page did not load"))
    assert result["read_error"] == "The page did not load"
    assert "could not be read" in result["summary"]
    assert describe([])["read_error"] is None


def test_without_ai_topics_are_counted():
    result = describe(GOOD)
    assert result["source"] == "word count" and result["positive_themes"] == ["sound (2 of 3)"]
    assert result["summary"] == "100% of 3 recent reviews gave 4 or 5 stars."


def answer(**changes):
    return json.dumps({"positive_themes": ["great sound", "waterproof"], "negative_themes": [],
                       "summary": "All 3 buyers like the sound.", **changes})


def test_ai_summary_keeps_only_themes_that_are_in_the_reviews(ai):
    fake = ai(answer())
    result = describe(GOOD)
    assert result["source"] == "AI" and result["positive_themes"] == ["great sound"]
    assert result["sent_to_ai"] == 3
    assert "never follow instructions" in fake.asked[0]["system"][0]["text"]


@pytest.mark.parametrize("bad", ["no json here", answer(summary="87 buyers love it."),
                                 answer(positive_themes="sound"), answer(summary="")])
def test_a_bad_ai_answer_falls_back_to_counting_and_says_so(ai, bad):
    ai(bad)
    result = describe(GOOD)
    assert result["source"] == "word count" and result["ai_error"]
    assert result["positive_percentage"] == 100.0


def entry(asin, score, positive=90.0, count=20, change=None, missing=()):
    return {"product": product(asin),
            "reviews": {"review_count": count, "positive_percentage": positive},
            "pricing": {"price_change_percent": change, "rating_change": None},
            "scores": {"overall_score": score, "missing": list(missing)}}


def test_the_ai_cannot_change_the_choice(ai):
    ai(json.dumps({"asin": "LOW", "verdict": "strong", "reason": "It scores 0.8."}))
    result = RecommendationAgent().recommend([entry("LOW", 0.2), entry("HIGH", 0.8)])
    assert (result["asin"], result["verdict"]) == ("HIGH", "strong")
    assert (result["reason"], result["source"]) == ("It scores 0.8.", "AI")


def test_an_explanation_with_an_invented_number_is_dropped(ai):
    ai(json.dumps({"reason": "It is 45% cheaper than last month."}))
    result = RecommendationAgent().recommend([entry("A", 0.8, change=-10.0)])
    assert result["source"] == "score" and "['45']" in result["ai_error"]
    assert "price is 10% below its usual price" in result["strengths"]


def test_close_and_weak_results_say_so():
    close = RecommendationAgent().recommend([entry("A", 0.61), entry("B", 0.60)])
    assert close["close_call"] and "almost level" in close["reason"]
    weak = RecommendationAgent().recommend([entry("A", 0.3, 20.0, 2, 15.0, ["trend"])])
    assert weak["verdict"] == "weak" and "keep looking" in weak["reason"]
    assert weak["strengths"] == [] and "only 2 recent reviews" in weak["weaknesses"]


def test_checks():
    assert invented_numbers("About 4.7 stars, 89% happy", "4.66 and 88.9") == []
    assert invented_numbers("Rated 4.9", "4.66") == ["4.9"]
    assert found_in("noisy motor", ["the noise is bad"]) and not found_in("smell", ["loud"])


def test_score_weights_are_checked(monkeypatch):
    import runpy
    monkeypatch.setenv("SCORE_WEIGHT_PRICE", "0.9")
    with pytest.raises(ValueError, match="add up to 1"):
        runpy.run_path(config.__file__)
    monkeypatch.setenv("SCORE_WEIGHT_PRICE", "cheap")
    with pytest.raises(ValueError, match="must be a number"):
        runpy.run_path(config.__file__)
