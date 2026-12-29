"""The live reader. No test ever contacts Amazon: real Chrome reads pages made here."""
import http.server
import socket
import threading

import pytest

from product_intelligence import config
from product_intelligence.pipeline import Search, collect
from product_intelligence.providers import parsing
from product_intelligence.providers.amazon import AmazonProvider
from product_intelligence.providers.base import PageUnreadableError, ProviderError


@pytest.mark.parametrize(("text", "amount", "money"), [
    ("$1,234.56", 1234.56, "$"), ("1.234,56 €", 1234.56, "€"), ("￥3,807", 3807, "¥"),
    ("1 234,56 zł", 1234.56, "zł"), ("₹1,29,999", 129999, "₹"), ("$12.5", 12.5, "$"),
    ("EUR 12.99", 12.99, "€"), ("CA$38.07", 38.07, "C$"), ("R 1 299,00", 1299, "R"),
    ("R$ 59,90", 59.9, "R$"), ("38.07", 38.07, None), ("", None, None)])
def test_prices(text, amount, money):
    assert (parsing.price(text), parsing.currency(text)) == (amount, money)


@pytest.mark.parametrize(("text", "stars"), [
    ("4.5 out of 5 stars", 4.5), ("4,5 von 5 Sternen", 4.5), ("5つ星のうち4.5", 4.5),
    ("5 yıldız üzerinden 4,5", 4.5), ("4,0 su 5 stelle", 4.0), ("", None), ("12 of 100", None)])
def test_stars(text, stars):
    assert parsing.stars(text) == stars


@pytest.mark.parametrize("text", [
    "Reviewed in the United States on July 15, 2025",
    "Reviewed in the United Kingdom on 15 July 2025",
    "Rezension aus Deutschland vom 15. Juli 2025", "Commenté en France le 15 juillet 2025",
    "Recensito in Italia il 15 luglio 2025", "Revisado en España el 15 de julio de 2025",
    "Avaliado no Brasil em 15 de julho de 2025", "Beoordeeld in Nederland op 15 juli 2025",
    "Recenserad i Sverige den 15 juli 2025", "Opinia napisana w Polsce dnia 15 lipca 2025",
    "Türkiye'de 15 Temmuz 2025 tarihinde değerlendirildi", "2025年7月15日に日本でレビュー済み"])
def test_dates_from_every_shop(text):
    assert parsing.review_date(text) == "2025-07-15"


def test_first_of_the_month_in_french():
    assert parsing.review_date("Commenté en Belgique le 1er février 2025") == "2025-02-01"


@pytest.mark.parametrize("text", ["", "last week", "Reviewed on 45 July 2025", "15 Floréal 2025"])
def test_an_unreadable_date_is_not_guessed(text):
    assert parsing.review_date(text) == ""


def tile(asin, title, price="$20.00", ad=False, stars="4.5 out of 5 stars", extra=""):
    rated = f'<span class="a-icon-alt">{stars}</span><a aria-label="1,200 ratings">x</a>'
    return f"""<div data-component-type="s-search-result" data-asin="{asin}">
      <h2><span>{title}</span></h2>{'<a href="/sspa/click?x">ad</a>' if ad else ''}
      {rated if stars else ''}
      <span class="a-price"><span class="a-offscreen">{price}</span></span> {extra}</div>"""


def review(n, stars, date, text):
    return f"""<div data-hook="review" id="R{n}"><i data-hook="cmps-review-star-rating">
      <span>{stars}</span></i><span data-hook="review-date">{date}</span>
      <span data-hook="review-body">{text} Read more</span></div>"""


A, B, C, AD = "B0TESTAAAA", "B0TESTBBBB", "B0TESTCCCC", "B0TESTDDDD"


def product_page(asin):
    if asin == C:
        return "<title>Robot Check</title><form action='/errors/validateCaptcha'></form>"
    day = "Rezension aus Deutschland vom 15. Juli 2025"
    shares = '<a aria-label="80 percent of reviews have 5 stars"></a>'
    return (f"<title>{asin}</title><h1 id='productTitle'>{asin}</h1>{shares}"
            + review(1, "4,0 von 5 Sternen", day, f"About {asin}."))


class Site(http.server.BaseHTTPRequestHandler):
    search = ""

    def do_GET(self):  # noqa: N802 - http.server chose this name
        page = self.search if self.path.startswith("/s?") else product_page(self.path[-10:])
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(f"<!doctype html>{page}".encode())

    def log_message(self, *args):
        pass


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setattr("product_intelligence.providers.amazon.time.sleep", lambda s: None)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    provider = AmazonProvider(base_url=f"http://127.0.0.1:{server.server_port}", patience=1)
    try:
        provider._browser()
    except ProviderError as exc:
        pytest.skip(str(exc))
    yield provider
    provider.close()
    server.shutdown()


def test_real_chrome_reads_search_and_product_pages(site):
    Site.search = "<title>Search</title>" + "".join([
        tile(AD, "An ad", ad=True, stars=""), tile(A, "First", extra="2K+ bought in past month"),
        tile(A, "First again"), tile(B, "Second", price="38,07 €"), tile(C, "Third")])
    found = site.search_products("speaker", "US", 8)
    assert [p["asin"] for p in found] == [A, B, C] and site.counts["ads_skipped"] == 1
    assert found[0] == {"asin": A, "title": "First", "price": 20.0, "currency": "$", "rating": 4.5,
                        "review_count": 1200, "monthly_purchases": 2000}
    assert (found[1]["price"], found[1]["currency"]) == (38.07, "€")

    site.prefetch_reviews([A, B, C], "US")
    assert site.counts["product_pages"] == 3
    for asin in (A, B):  # each review belongs to the page it came from
        [only] = site.get_reviews(asin, "US")
        assert only["text"] == f"About {asin}." and only["rating"] == 4
        assert only["date"] == "2025-07-15"
        assert site.get_rating_histogram(asin) == {5: 80}
    with pytest.raises(PageUnreadableError, match="not a robot"):
        site.get_reviews(C, "US")
    assert site.counts["product_pages"] == 3  # nothing was opened twice
    assert site.get_price_history(A, "US")[-1]["price"] == 20.0


def test_real_chrome_runs_a_whole_search(site):
    Site.search = "<title>Search</title>" + tile(A, "First") + tile(C, "Third")
    result = collect(Search("speaker"), site)
    assert result["complete"] and len(result["products"]) == 2
    assert "not a robot" in result["warnings"][0]
    assert site._driver is None


@pytest.mark.parametrize(("page", "code"), [
    ("<title>Sorry! Something went wrong!</title>", "error_page"),
    ("<title>Robot Check</title>", "robot_check"), ("<title>New look</title>", "nothing_found")])
def test_error_pages_are_not_empty_results(site, page, code):
    Site.search = page
    with pytest.raises(ProviderError) as error:
        site.search_products("speaker", "US", 8)
    assert error.value.code == code
    assert site.counts["search_pages"] == (1 if code == "robot_check" else 2)


def test_a_dead_connection_is_not_an_empty_result(site):
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        site.base_url = f"http://127.0.0.1:{free.getsockname()[1]}"
    with pytest.raises(ProviderError, match="could not be opened"):
        site.search_products("speaker", "US", 8)


def test_no_chrome_is_explained(monkeypatch):
    from selenium import webdriver
    from selenium.common.exceptions import NoSuchDriverException

    def none(**kwargs):
        raise NoSuchDriverException("no driver")
    monkeypatch.setattr(webdriver, "Chrome", none)
    with pytest.raises(ProviderError, match="nothing was asked of Amazon"):
        AmazonProvider().search_products("speaker", "US", 8)


def test_prices_are_remembered_day_by_day_and_per_currency(monkeypatch):
    from datetime import date

    from product_intelligence import store
    monkeypatch.setattr(store, "today", lambda: date(2026, 12, 1))
    store.remember_price(A, "US", "$", 50.0)
    monkeypatch.setattr(store, "today", lambda: date(2026, 12, 2))
    assert [p["price"] for p in store.remember_price(A, "US", "$", 40.0)] == [50.0, 40.0]
    assert len(store.remember_price(A, "US", "€", 38.0)) == 1


def test_live_pages_are_off_unless_asked_for():
    assert config.DATA_SOURCE == "sample"
