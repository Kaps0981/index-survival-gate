"""Input signals for a single query / candidate page."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Intent(str, Enum):
    """Search intent of the query — drives RPM and AI-Overview cannibalization risk."""

    TRANSACTIONAL_TOOL = "transactional_tool"  # calculator/converter: get answer, bounce
    INFORMATIONAL = "informational"
    COMMERCIAL = "commercial"  # comparisons, "best X for Y" — affiliate/lead-gen friendly


class Verdict(str, Enum):
    BUILD = "BUILD"              # genuinely winnable; ship it
    FUNNEL_ONLY = "FUNNEL_ONLY"  # can exist, but only as engagement/lead funnel, not SEO-revenue
    DONT_BUILD = "DONT_BUILD"    # will not durably index/rank; don't spend the build


@dataclass
class QuerySignals:
    """The signals the gate scores. Most map to a real SERP/page check you can automate.

    Anything you can't measure yet, leave at its (pessimistic-leaning) default and
    refine later — the gate degrades gracefully.
    """

    query: str
    ai_overview_present: bool = False     # does an AI Overview / onebox answer this in-SERP?
    top_incumbent_da: int = 0             # 0-100; strongest competitor's domain authority in top 5
    content_uniqueness: float = 0.5       # 0-1; from your qwen3/Gemini gates. <0.30 == thin/derivative
    is_ymyl: bool = False                 # finance/health/legal -> strict E-E-A-T + longer sandbox
    has_named_author: bool = False        # real-name, credentialed byline (E-E-A-T signal)
    has_proprietary_data: bool = False    # live/computed data a template-filler can't replicate
    intent: Intent = Intent.INFORMATIONAL
    domain_age_months: int = 0            # age of the domain you'd publish on
    search_volume: int = 0               # optional; prioritization only, not scored
    estimated_rpm: float = 0.0           # optional; prioritization only, not scored

    def __post_init__(self) -> None:
        if isinstance(self.intent, str):
            self.intent = Intent(self.intent)
        if not 0.0 <= self.content_uniqueness <= 1.0:
            raise ValueError("content_uniqueness must be in [0.0, 1.0]")
        if not 0 <= self.top_incumbent_da <= 100:
            raise ValueError("top_incumbent_da must be in [0, 100]")
        if self.domain_age_months < 0:
            raise ValueError("domain_age_months must be >= 0")
