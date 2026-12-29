from datetime import date

import pytest

from product_intelligence.analysis.prices import analyze_price_history
from product_intelligence.analysis.ratings import rating_change
from product_intelligence.analysis.reviews import (
    calculate_statistics,
    deduplicate,
    filter_recent,
    sample_representative,
)
from product_intelligence.analysis.scoring import compute_score, verdict
from product_intelligence.analysis.themes import find_themes
from tests.conftest import days_ago, reviews


def test_only_reviews_inside_the_window_count():
    found = reviews((5, 5, ""), (45, 5, ""), (200, 5, ""))
    assert len(filter_recent(found, 90)) == 2
    assert len(filter_recent(found, 30)) == 1


def test_undated_and_future_reviews_do_not_count():
    assert filter_recent([{"rating": 5, "date": ""}, {"rating": 5},
                          {"rating": 5, "date": days_ago(-30)}], 90) == []


def test_repeats_are_dropped_but_reviews_without_an_id_are_kept_apart():
    same = {"review_id": "R1", "rating": 5}
    nameless = [{"review_id": "", "rating": r, "text": t, "date": "2026-01-01"}
                for r, t in ((5, "Great"), (1, "Broke"), (1, "Broke"))]
    assert len(deduplicate([same, same, *nameless])) == 3


def test_statistics():
    stats = calculate_statistics(reviews((1, 5, ""), (1, 5, ""), (1, 1, "")))
    assert stats["rating_distribution"] == {"1": 1, "2": 0, "3": 0, "4": 0, "5": 2}
    assert (stats["positive_percentage"], stats["negative_percentage"]) == (66.7, 33.3)
    assert calculate_statistics([])["positive_percentage"] is None


def test_the_ai_gets_a_few_short_reviews_and_no_neutral_ones():
    many = reviews(*[(1, 5, "x" * 2000)] * 20, (1, 3, "meh"), (1, 1, "bad"))
    sample = sample_representative(many, {5: 3, 1: 10})
    assert len(sample["positive"]) == 3 and len(sample["negative"]) == 1
    assert all(len(r["text"]) == 500 for r in sample["positive"])


def price(day, amount):
    return {"date": day, "price": amount}


def test_price_is_compared_with_its_usual_price():
    # Yesterday's price was already lower; compared with only that day, the drop would vanish.
    seen = [price("2026-06-01", 100.0), price("2026-06-10", 100.0), price("2026-06-20", 100.0),
            price("2026-06-21", 80.0), price("2026-06-22", 80.0)]
    result = analyze_price_history(seen[::-1])
    assert (result["current_price"], result["usual_price"]) == (80.0, 100.0)
    assert result["price_change_percent"] == -20.0


@pytest.mark.parametrize("seen", [[], [price("2026-07-01", 80.0)],
                                  [price("2025-01-01", 99.0), price("2026-07-01", 80.0)]])
def test_nothing_to_compare_with_means_no_trend(seen):
    result = analyze_price_history(seen)
    assert result["trend_available"] is False and result["price_change_percent"] is None


def test_rating_change_needs_three_reviews_on_each_side():
    today = date(2026, 11, 30)
    older = [{"rating": 5, "date": "2026-10-10"}] * 3
    newer = [{"rating": 3, "date": "2026-11-10"}] * 3
    assert rating_change(older + newer, 60, today)["rating_change"] == -2.0
    alone = rating_change(older + newer[:1], 60, today)
    assert alone["rating_change"] is None and alone["rating_trend_available"] is False


def score(stars, raters, positive, count):
    return compute_score({"rating": stars, "review_count": raters},
                         {"positive_percentage": positive, "review_count": count}, {})


def test_one_happy_buyer_does_not_beat_hundreds():
    lone, proven = score(5.0, 1, 100.0, 1), score(4.6, 4000, 92.0, 400)
    assert proven["overall_score"] > lone["overall_score"] + 0.1


def test_missing_evidence_is_named_and_counts_as_the_middle():
    empty = compute_score({}, {}, {})
    assert empty["overall_score"] == 0.5
    assert empty["missing"] == ["review", "rating", "price", "trend"]


def test_a_discount_and_rising_ratings_raise_the_score():
    facts = {"rating": 4.0}, {"positive_percentage": 80.0, "review_count": 20}
    up = compute_score(*facts, {"price_change_percent": -20.0, "rating_change": 0.5})
    down = compute_score(*facts, {"price_change_percent": 20.0, "rating_change": -0.5})
    assert up["overall_score"] > down["overall_score"] and up["missing"] == []


@pytest.mark.parametrize(("total", "count", "missing", "word"), [
    (0.8, 20, [], "strong"), (0.8, 2, [], "moderate"), (0.8, 20, ["price", "trend"], "moderate"),
    (0.6, 20, [], "moderate"), (0.4, 20, [], "weak")])
def test_thin_evidence_is_never_strong(total, count, missing, word):
    assert verdict({"overall_score": total, "missing": missing}, {"review_count": count}) == word


def test_themes_count_reviews_and_need_two():
    found = reviews((1, 5, "Battery lasts, battery charges fast"), (1, 5, "Good battery."),
                    (1, 5, "A nice outfit"), (1, 5, "It fits"))
    assert find_themes(found) == ["battery (2 of 4)"]  # "outfit" is not "fit"
