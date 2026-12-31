import re
import unicodedata

STOP = {
    "the",
    "a",
    "an",
    "of",
    "in",
    "on",
    "and",
    "or",
    "to",
    "for",
    "how",
    "does",
    "do",
    "is",
    "are",
    "what",
    "with",
    "can",
    "from",
    "their",
}


def keywords(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("-\n", "")
    return " ".join(text.lower().split())
