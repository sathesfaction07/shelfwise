"""Reading prices, stars and dates the way 25 different shops write them.

Anything that can't be read with certainty is None (or "" for a date), never a guess.
"""
import re
import unicodedata

# Codes and symbols, the longest and most specific first.
_CURRENCIES = [
    ("CDN$", "C$"), ("CA$", "C$"), ("MX$", "MX$"), ("COL$", "COP"), ("US$", "$"), ("AU$", "A$"),
    ("SG$", "S$"), ("C$", "C$"), ("R$", "R$"), ("S$", "S$"), ("A$", "A$"),
    ("USD", "$"), ("CAD", "C$"), ("MXN", "MX$"), ("BRL", "R$"), ("COP", "COP"), ("GBP", "£"),
    ("EUR", "€"), ("SEK", "kr"), ("PLN", "zł"), ("TRY", "₺"), ("TL", "₺"), ("AED", "AED"),
    ("SAR", "SAR"), ("EGP", "EGP"), ("ZAR", "R"), ("NGN", "₦"), ("INR", "₹"), ("JPY", "¥"),
    ("SGD", "S$"), ("AUD", "A$"), ("د.إ", "AED"), ("ر.س", "SAR"), ("ج.م", "EGP"),
    ("₹", "₹"), ("₦", "₦"), ("₺", "₺"), ("£", "£"), ("€", "€"), ("¥", "¥"), ("￥", "¥"),
    ("円", "¥"), ("zł", "zł"), ("kr", "kr"),
]


def currency(text: str) -> str | None:
    """The currency a price is written in. Amazon may show your own currency in a foreign shop."""
    for marker, symbol in _CURRENCIES:
        if marker in text:
            return symbol
    if re.search(r"\bR\s?\d", text):  # South African rand
        return "R"
    return "$" if "$" in text else None


def _digits(text: str) -> str:
    """Arabic and other digits as 0-9."""
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and unicodedata.digit(c, -1) >= 0
                   else {"٫": ".", "٬": ","}.get(c, c) for c in text)


def price(text: str) -> float | None:
    """"$1,234.56", "1.234,56 €", "￥3,807", "1 234,56 zł" as a number."""
    found = re.search(r"\d[\d.,\s\u00a0\u202f'’]*", _digits(text))
    if not found:
        return None
    number = re.sub(r"[\s'’]", "", found.group()).strip(".,")
    last = max(number.rfind("."), number.rfind(","))
    if last == -1:
        return float(number)
    both = "." in number and "," in number
    decimals = len(number) - last - 1
    # A single kind of mark followed by three digits, or used twice, separates thousands.
    if not both and (decimals == 3 or number.count(number[last]) > 1):
        return float(re.sub(r"[.,]", "", number))
    return float(re.sub(r"[.,]", "", number[:last]) + "." + number[last + 1:])


def stars(text: str) -> float | None:
    """"4.5 out of 5 stars", "4,5 von 5 Sternen", "5つ星のうち4.5", "5 yıldız üzerinden 4,5"."""
    numbers = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", _digits(text))]
    if not numbers or len(numbers) > 2 or max(numbers) > 5:
        return None
    if len(numbers) == 1:
        return numbers[0]
    # Japanese and Turkish write "out of 5" first.
    five_first = re.search(r"つ星のうち|yıldız üzerinden", text)
    return numbers[1] if five_first else numbers[0]


_MONTHS = [
    "january jan enero janeiro januar janvier gennaio januari stycznia ocak يناير",
    "february feb febrero fevereiro februar février febbraio februari lutego şubat فبراير",
    "march mar marzo março märz mars maart marca mart مارس",
    "april apr abril avril aprile kwietnia nisan أبريل ابريل",
    "may mayo maio mai maggio mei maj maja mayıs مايو",
    "june jun junio junho juni juin giugno czerwca haziran يونيو",
    "july jul julio julho juli juillet luglio lipca temmuz يوليو",
    "august aug agosto août augustus augusti sierpnia ağustos أغسطس اغسطس",
    "september sep sept septiembre setembro septembre settembre września eylül سبتمبر",
    "october oct octubre outubro oktober octobre ottobre października ekim أكتوبر اكتوبر",
    "november nov noviembre novembro novembre listopada kasım نوفمبر",
    "december dec diciembre dezembro dezember décembre dicembre grudnia aralık ديسمبر",
]
_MONTH_NUMBER = {name: n for n, names in enumerate(_MONTHS, 1) for name in names.split()}


def review_date(text: str) -> str:
    """"Reviewed in India on 3 May 2025", "vom 15. Juli 2025", "2025年7月15日に..." as 2025-07-15.
    An unknown way of writing a date gives "" and that review is not counted."""
    text = _digits(text)
    if found := re.search(r"(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日", text):
        year, month, day = map(int, found.groups())
    elif found := re.search(r"([^\W\d_]+)\.?\s+(\d{1,2}),?\s+(\d{4})\b", text):
        month, day, year = _month(found[1]), int(found[2]), int(found[3])
    elif found := re.search(r"\b(\d{1,2})(?:er|º)?\.?\s+(?:de\s+)?([^\W\d_]+)\.?,?\s+"
                            r"(?:de\s+)?(\d{4})\b", text):
        day, month, year = int(found[1]), _month(found[2]), int(found[3])
    else:
        return ""
    if not month or not 1 <= month <= 12 or not 1 <= day <= 31:
        return ""
    return f"{year:04d}-{month:02d}-{day:02d}"


def _month(name: str) -> int | None:
    # Turkish İ and ı don't survive lower() the way the month table is written.
    return _MONTH_NUMBER.get(name.replace("İ", "i").lower().replace("i̇", "i"))
