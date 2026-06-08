"""Input signals for a single query / candidate page.

PLAIN ENGLISH: This file defines the "form" we fill out for each page idea.
Each page idea gets a few facts attached to it (Is it about money? Is the website
new? etc.), and the scorer in scorer.py reads those facts to decide BUILD / SKIP.
"""
# `from __future__ import annotations` is a small future-proofing line. It lets us
# write modern type hints (like `str | None`) even on older Python. Safe to ignore.
from __future__ import annotations

# `dataclass` is a Python shortcut for making a class whose only job is to hold data.
from dataclasses import dataclass
# `Enum` = "enumeration" = a fixed list of named choices, like multiple-choice answers.
from enum import Enum


# An Enum so the rest of the code can only use these three exact intents (no typos).
# `(str, Enum)` means each choice also behaves like the text string next to it.
class Intent(str, Enum):
    """What is the person searching actually trying to do?"""

    TRANSACTIONAL_TOOL = "transactional_tool"  # wants a quick answer (a calculator/converter) then leaves
    INFORMATIONAL = "informational"            # wants to read/learn something
    COMMERCIAL = "commercial"                  # comparing options before buying ("best X for Y")


# The three possible "traffic light" answers the tool can give.
class Verdict(str, Enum):
    BUILD = "BUILD"               # green light: worth building, it can win
    FUNNEL_ONLY = "FUNNEL_ONLY"   # yellow: can exist, but won't earn ad money — use it to attract people
    DONT_BUILD = "DONT_BUILD"     # red light: Google won't show it; don't waste the effort


# `@dataclass` auto-writes the boring setup code, so we just list the facts we want.
@dataclass
class QuerySignals:
    """All the facts we collect about ONE page idea.

    Each line below is one fact. The `= something` part is the DEFAULT value used
    when you don't provide that fact — so you only have to fill in what you know.
    """

    query: str                            # the actual search phrase, e.g. "loan calculator"
    ai_overview_present: bool = False     # True if Google already answers this at the top of the page
    top_incumbent_da: int = 0             # 0-100 "fame score" of the strongest website already winning this
    content_uniqueness: float = 0.5       # 0-1: how original your page is (1 = totally unique, 0 = copy-paste)
    is_ymyl: bool = False                 # True if it's about Money/Health/Law (Google is extra strict here)
    has_named_author: bool = False        # True if a real, named expert wrote it
    has_proprietary_data: bool = False    # True if you have special data nobody else has (your superpower)
    intent: Intent = Intent.INFORMATIONAL # one of the Intent choices above
    domain_age_months: int = 0            # how many months old your website is (new sites are distrusted)
    search_volume: int = 0                # how many people search this (we only use it to sort, not to score)
    estimated_rpm: float = 0.0            # rough $ per 1000 views (also just for sorting, not scoring)

    # `__post_init__` runs automatically right after a QuerySignals is created.
    # We use it to catch obviously-wrong inputs early, so bad data fails loudly
    # instead of silently producing a nonsense score.
    def __post_init__(self) -> None:
        # If someone passed the intent as plain text ("transactional_tool"),
        # turn it into the proper Intent choice.
        if isinstance(self.intent, str):
            self.intent = Intent(self.intent)
        # `0.0 <= x <= 1.0` is Python for "x is between 0 and 1". `not (...)` means "if it ISN'T".
        if not 0.0 <= self.content_uniqueness <= 1.0:
            raise ValueError("content_uniqueness must be in [0.0, 1.0]")
        if not 0 <= self.top_incumbent_da <= 100:
            raise ValueError("top_incumbent_da must be in [0, 100]")
        if self.domain_age_months < 0:
            raise ValueError("domain_age_months must be >= 0")
