"""Checks on what an AI wrote, before anyone sees it."""
import re

_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text: str) -> list[str]:
    return [n.replace(",", ".") for n in _NUMBER.findall(text)]


def invented_numbers(written: str, evidence: str) -> list[str]:
    """Numbers in the text that are not in the evidence, allowing for rounding."""
    known = [abs(float(n)) for n in _numbers(evidence)]
    wrong = []
    for number in _numbers(written):
        places = len(number.partition(".")[2])
        if not any(abs(round(k, places) - float(number)) < 1e-9 for k in known):
            wrong.append(number)
    return wrong


def found_in(theme: str, texts: list[str]) -> bool:
    """Does at least one longer word of the theme appear in the reviews? ("noisy" finds "noise")"""
    words = [w[:4] for w in re.findall(r"[^\W\d_]{4,}", theme.lower())]
    everything = " ".join(texts).lower()
    return any(re.search(rf"\b{re.escape(w)}", everything) for w in words)
