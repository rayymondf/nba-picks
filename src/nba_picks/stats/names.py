"""Match players and teams between sources that spell them differently."""

import unicodedata
from functools import lru_cache

SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}


@lru_cache(maxsize=10_000)
def plain_name(name: str) -> str:
    """Spelling that matches across sources: no accents, punctuation or Jr."""
    letters = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = letters.replace(".", "").replace("'", "").replace("-", " ").split()
    return " ".join(word for word in words if word not in SUFFIXES)


def nickname(team: str) -> str:
    """The last word: feeds disagree on "LA Clippers" and "Los Angeles Clippers"."""
    return team.split()[-1].lower()
