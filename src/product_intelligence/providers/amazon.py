"""Live Amazon pages, read with your own Chrome.

Amazon's Conditions of Use forbid robots and data mining without its written permission, so this
is switched off by default. It is here to show the same steps on real pages, for small personal
experiments. It does nothing to hide that it is a robot, and it stops when Amazon asks for a check.
For real use, ask for access to Amazon's official product API.

Amazon changes its pages often, and then the selectors below stop finding things.
"""
import atexit
import re
import time
import weakref
from urllib.parse import quote_plus

from product_intelligence import config, store
from product_intelligence.observability.logging import log_error, log_event
from product_intelligence.providers import parsing
from product_intelligence.providers.base import (
    PageUnreadableError,
    ProductDataProvider,
    ProviderError,
)

TILES = "div[data-component-type='s-search-result']"
REVIEWS = "div[data-hook='review']"
ASIN = re.compile(r"[A-Z0-9]{10}")

_open: weakref.WeakSet = weakref.WeakSet()


@atexit.register
def _close_all() -> None:
    for provider in list(_open):
        provider.close()


def _text(element, selector: str, attribute: str = "textContent") -> str:
    """The text of the first match, or "" if there is none."""
    from selenium.webdriver.common.by import By

    found = element.find_elements(By.CSS_SELECTOR, selector)
    return ((found[0].get_attribute(attribute) or "").strip()) if found else ""


def check_page(driver, domain: str) -> None:
    """Stop if Amazon sent an error page or a robot check instead of what was asked for."""
    from selenium.webdriver.common.by import By

    title = (driver.title or "").lower()
    if "robot check" in title or driver.find_elements(
            By.CSS_SELECTOR, "#captchacharacters, form[action*='validateCaptcha']"):
        raise ProviderError(
            f"{domain} asked to prove that you are not a robot. Shelfwise is one, so it stopped.",
            "robot_check")
    if "something went wrong" in title or "service unavailable" in title:
        raise ProviderError(f"{domain} sent its own error page. Try again later.", "error_page")


class AmazonProvider(ProductDataProvider):
    def __init__(self, progress=None, headless: bool = True, base_url: str | None = None,
                 patience: float = 12):
        self.progress = progress
        self.headless = headless
        self.base_url = base_url  # the tests point this at pages on this computer
        self.patience = patience  # seconds to wait for a page to fill
        self._driver = None
        self._products: dict[str, dict] = {}
        self._pages: dict[str, dict | PageUnreadableError] = {}
        self.counts = {"search_pages": 0, "product_pages": 0, "reviews": 0, "ads_skipped": 0}

    def name(self, search) -> str:
        return f"live pages of www.{config.MARKETPLACES[search.country][0]}"

    def _url(self, country: str, path: str) -> str:
        return (self.base_url or f"https://www.{config.MARKETPLACES[country][0]}") + path

    def _count(self, **more: int) -> None:
        for name, n in more.items():
            self.counts[name] += n
        if self.progress:
            self.progress(dict(self.counts))

    def _browser(self):
        if self._driver is None:
            try:
                from selenium import webdriver
                from selenium.common.exceptions import WebDriverException
            except ImportError:
                raise ProviderError('Reading live pages needs one more package: '
                                    'pip install -e ".[amazon]"', "not_installed") from None
            options = webdriver.ChromeOptions()
            if self.headless:
                options.add_argument("--headless=new")
            options.page_load_strategy = "eager"
            # On Windows, Chrome would otherwise keep the web server's port open after it stops.
            service = webdriver.ChromeService(popen_kw={"close_fds": True})
            try:
                self._driver = webdriver.Chrome(options=options, service=service)
            except (WebDriverException, OSError) as exc:
                log_error("chrome_did_not_start", exc)
                raise ProviderError(
                    "Chrome could not be started, so nothing was asked of Amazon. Check that "
                    "Google Chrome is installed. The first start also needs to download its "
                    "driver.", "no_browser") from exc
            self._driver.set_page_load_timeout(25)
            _open.add(self)
        return self._driver

    def close(self) -> None:
        driver, self._driver = self._driver, None
        if driver is not None:
            try:
                driver.quit()
            except Exception as exc:  # noqa: BLE001 - it is going away either way
                log_error("chrome_did_not_close", exc)

    # Search ------------------------------------------------------------------------------------

    def search_products(self, product: str, country: str, max_results: int) -> list[dict]:
        from selenium.common.exceptions import TimeoutException, WebDriverException

        domain = config.MARKETPLACES[country][0]
        for attempt in (1, 2):
            driver = self._browser()
            try:
                driver.get(self._url(country, f"/s?k={quote_plus(product)}"))
                self._count(search_pages=1)
                check_page(driver, domain)
                self._wait_for(TILES)
                found = self._read_tiles(country, max_results)
                log_event("amazon_search", country=country, found=len(found), attempt=attempt)
                if found:
                    return found
                if attempt == 2:
                    raise ProviderError(
                        f"No products could be read from {domain}. Either it has none for this "
                        "search, or its pages have changed and Shelfwise can't read them any more.",
                        "nothing_found")
            except ProviderError as exc:
                if exc.code != "error_page" or attempt == 2:
                    raise
            except (TimeoutException, WebDriverException) as exc:
                log_error("amazon_search_failed", exc, attempt=attempt)
                if attempt == 2:
                    raise ProviderError(f"{domain} could not be opened: {type(exc).__name__}. "
                                        "Check your connection and try again.",
                                        "no_connection") from exc
            # Amazon sometimes sends an empty or broken page. One new browser window, once.
            self.close()
            time.sleep(2)
        raise AssertionError("unreachable")

    def _wait_for(self, selector: str) -> None:
        from selenium.common.exceptions import TimeoutException
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait

        try:
            WebDriverWait(self._driver, self.patience).until(
                lambda d: d.find_elements(By.CSS_SELECTOR, selector))
        except TimeoutException:
            pass  # whoever reads the page next notices what is missing

    def _read_tiles(self, country: str, max_results: int) -> list[dict]:
        from selenium.webdriver.common.by import By

        found: dict[str, dict] = {}
        for tile in self._driver.find_elements(By.CSS_SELECTOR, TILES):
            asin = tile.get_attribute("data-asin") or ""
            title = _text(tile, "h2 span") or _text(tile, "h2")
            if not ASIN.fullmatch(asin) or asin in found or not title:
                continue
            price_text = _text(tile, "span.a-price span.a-offscreen")
            price = parsing.price(price_text)
            count = re.sub(r"\D", "", _text(tile, "a[aria-label*='rating']", "aria-label"))
            bought = re.search(r"([\d.,]+)\s*(K?)\+?\s*bought in past month",
                               tile.get_attribute("textContent") or "")
            product = {
                "asin": asin, "title": title, "price": price,
                "currency": (parsing.currency(price_text) or config.MARKETPLACES[country][1])
                if price is not None else None,
                "rating": parsing.stars(_text(tile, "span.a-icon-alt")),
                "review_count": int(count) if count else None,
                "monthly_purchases": int(float(bought[1].replace(",", ""))
                                         * (1000 if bought[2] else 1)) if bought else None,
            }
            is_ad = bool(_text(tile, "span.puis-sponsored-label-text")
                         or tile.find_elements(By.CSS_SELECTOR, "a[href*='/sspa/click']"))
            if is_ad and not (product["rating"] and product["review_count"]):
                self._count(ads_skipped=1)
                continue
            found[asin] = self._products[asin] = product
            if len(found) == max_results:
                break
        return list(found.values())

    # Product pages -----------------------------------------------------------------------------

    def prefetch_reviews(self, asins: list[str], country: str) -> None:
        """Open all pages in tabs at once, then read them one by one. Much faster than in turn."""
        from selenium.common.exceptions import WebDriverException

        todo = [a for a in asins if a not in self._pages]
        if not todo:
            return
        driver = self._browser()
        try:
            home = driver.current_window_handle
            for asin in todo:
                driver.execute_script("window.open(arguments[0]);",
                                      self._url(country, f"/dp/{asin}"))
                self._count(product_pages=1)
            for tab in [h for h in driver.window_handles if h != home]:
                driver.switch_to.window(tab)
                self._wait_for(f"#productTitle, {REVIEWS}")
                # The order of the tabs isn't guaranteed, so the address says whose page it is.
                asin = next((a for a in todo if f"/dp/{a}" in driver.current_url), None)
                if asin:
                    self._pages[asin] = self._read_page(country)
                driver.close()
            driver.switch_to.window(home)
        except WebDriverException as exc:
            log_error("amazon_tabs_failed", exc)
            self.close()
        # Tabs that did not load are tried once more on their own, by get_reviews().

    def _read_page(self, country: str) -> dict | PageUnreadableError:
        from selenium.webdriver.common.by import By

        try:
            check_page(self._driver, config.MARKETPLACES[country][0])
        except ProviderError as exc:
            return PageUnreadableError(str(exc), exc.code)
        if not self._driver.find_elements(By.CSS_SELECTOR, f"#productTitle, {REVIEWS}"):
            return PageUnreadableError("The product page did not load, so its reviews are unknown.",
                                  "page_unreadable")
        shares = {}
        for row in self._driver.find_elements(
                By.CSS_SELECTOR, "[aria-label*='percent of reviews have']"):
            label = re.search(r"(\d+)\s*percent of reviews have\s*(\d)\s*star",
                              row.get_attribute("aria-label") or "")
            if label:
                shares[int(label[2])] = int(label[1])
        reviews = [r for e in self._driver.find_elements(By.CSS_SELECTOR, REVIEWS)
                   if (r := self._read_review(e))]
        self._count(reviews=len(reviews))
        return {"reviews": reviews, "shares": shares or None}

    @staticmethod
    def _read_review(element) -> dict | None:
        rating = parsing.stars(_text(element, "i[data-hook$='review-star-rating'] span"))
        text = _text(element, "span[data-hook='review-body'], "
                              "[data-hook='reviewRichContentContainer']")
        if rating is None:
            return None
        votes = re.sub(r"\D", "", _text(element, "span[data-hook='helpful-vote-statement']"))
        return {"review_id": element.get_attribute("id") or "", "rating": int(rating),
                "title": _text(element, "[data-hook='reviewTitle'], [data-hook='review-title'] "
                                        "span:not([class*='a-letter-space']):not(.a-icon-alt)"),
                "text": re.sub(r"(?:Read more|Read less)+\s*$", "", text).strip(),
                "date": parsing.review_date(_text(element, "span[data-hook='review-date']")),
                "helpful_votes": int(votes) if votes else 0}

    def _page(self, asin: str, country: str) -> dict:
        if asin not in self._pages:
            from selenium.common.exceptions import WebDriverException

            try:
                self._browser().get(self._url(country, f"/dp/{asin}"))
                self._count(product_pages=1)
                self._wait_for(f"#productTitle, {REVIEWS}")
                self._pages[asin] = self._read_page(country)
            except WebDriverException as exc:
                log_error("amazon_page_failed", exc, asin=asin)
                self._pages[asin] = PageUnreadableError(
                    "The product page did not load, so its reviews are unknown.",
                    "page_unreadable")
        page = self._pages[asin]
        if isinstance(page, PageUnreadableError):
            raise page
        return page

    def get_reviews(self, asin: str, country: str) -> list[dict]:
        return list(self._page(asin, country)["reviews"])

    def get_rating_histogram(self, asin: str) -> dict[int, int] | None:
        page = self._pages.get(asin)
        return page["shares"] if isinstance(page, dict) else None

    def get_price_history(self, asin: str, country: str) -> list[dict]:
        product = self._products.get(asin)
        if not product or product["price"] is None:
            return []
        return store.remember_price(asin, country, product["currency"], product["price"])
