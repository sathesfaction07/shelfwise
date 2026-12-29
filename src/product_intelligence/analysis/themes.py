"""What reviews talk about, found by looking for words. No AI.

It counts mentions. It can't tell "the battery is great" from "the battery could be better", which
is why the results say "mentioned in" and never "praised for".
"""
import re

TOPICS = {
    "sound": r"sound\w*|bass|audio|treble",
    "battery": r"batter(?:y|ies)|charg\w+",
    "noise": r"nois[ey]\w*|loud\w*|quiet\w*|silent\w*",
    "connection": r"bluetooth|connect\w*|pair(?:s|ed|ing)|wifi|wi-fi",
    "comfort": r"comfort\w*|uncomfortabl\w+|cushion\w*|hurts?",
    "size and fit": r"fits?|fitted|size[ds]?|sizing|too (?:big|small|short|long|thin|thick)",
    "price": r"price[ds]?|pricey|value|cheap\w*|expensive|money",
    "build quality": r"built|build|sturdy|solid|flims\w+|durab\w+|plastic",
    "breaking": r"brok\w+|breaks?|cracked|stopped working|fell apart|died|peel\w+",
    "leaking": r"leak\w*|drips?|dripping",
    "smell": r"smell\w*|odou?r\w*",
    "ease of use": r"easy|easily|simple|simply|confusing|complicated|instructions?",
    "cleaning": r"clean\w*|wash\w*|limescale",
    "grip": r"grip\w*|slip\w*",
    "speed": r"fast|quick\w*|slow\w*",
    "delivery": r"deliver\w+|shipping|packag\w+|arrived",
}
_PATTERNS = {name: re.compile(rf"\b(?:{words})\b", re.I) for name, words in TOPICS.items()}


def find_themes(reviews: list[dict], limit: int = 3) -> list[str]:
    """The topics most reviews mention, such as "battery (4 of 6)". One mention is not a theme."""
    texts = [f"{r.get('title', '')} {r.get('text', '')}" for r in reviews]
    counts = {name: sum(bool(p.search(t)) for t in texts) for name, p in _PATTERNS.items()}
    top = sorted(((n, name) for name, n in counts.items() if n >= 2), key=lambda x: -x[0])
    return [f"{name} ({n} of {len(texts)})" for n, name in top[:limit]]
