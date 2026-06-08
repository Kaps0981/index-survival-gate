"""The scoring rubric.

Encodes hard-won 2026 SEO reality (and one operator's GSC receipts):
  * thin/derivative AI pages on a young domain die in "Crawled - currently not indexed"
  * YMYL queries without a credentialed author hit the E-E-A-T wall
  * AI Overviews answer tool/converter queries in-SERP (~83% zero-click)
  * entrenched, link-rich incumbents own the high-volume SERPs
  * "rich-dataset" / proprietary-data programs are what survived Google's scaled-content filtering

The output is a 0-100 Index-Survival Score, a BUILD/FUNNEL_ONLY/DONT_BUILD verdict,
and an ordered list of the highest-leverage factors (biggest drag first) so a human
or an upstream agent knows exactly what to fix — or to skip the page entirely.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .signals import Intent, QuerySignals, Verdict

SANDBOX_MONTHS = 12        # new-domain ranking sandbox (longer for YMYL)
UNIQUENESS_FLOOR = 0.70    # below this, content reads as derivative
BUILD_THRESHOLD = 60.0
FUNNEL_THRESHOLD = 35.0


@dataclass
class ScoreResult:
    query: str
    score: float
    verdict: Verdict
    reasons: list = field(default_factory=list)  # ordered: biggest drag first
    hard_gate: str | None = None                 # set when a hard gate forced the verdict

    def as_row(self) -> dict:
        return {
            "query": self.query,
            "verdict": self.verdict.value,
            "score": self.score,
            "top_reason": self.reasons[0] if self.reasons else "",
            "hard_gate": self.hard_gate or "",
        }


def score_query(s: QuerySignals) -> ScoreResult:
    """Score a single query. Hard gates short-circuit to DONT_BUILD."""

    # --- Hard gates: the failure modes with firsthand GSC proof behind them ---
    if s.content_uniqueness < 0.30 and s.domain_age_months < SANDBOX_MONTHS:
        return ScoreResult(
            s.query, 0.0, Verdict.DONT_BUILD,
            ["Thin/derivative content on a young domain — the exact 'Crawled - currently "
             "not indexed' pattern. Add unique/computed data and real depth, or publish on "
             "an aged domain."],
            hard_gate="thin_content_new_domain",
        )
    if s.is_ymyl and not s.has_named_author and s.domain_age_months < SANDBOX_MONTHS:
        return ScoreResult(
            s.query, 5.0, Verdict.DONT_BUILD,
            ["YMYL query with no named author on a young domain — fails the E-E-A-T wall "
             "(~24% of YMYL ranking weight). Add a credentialed real-name author or avoid YMYL."],
            hard_gate="ymyl_no_authority",
        )

    score = 100.0
    # (reason_text, weight). weight > 0 hurts, weight < 0 helps. Sorted desc => biggest drag first.
    weighted: list[tuple[str, float]] = []

    if s.ai_overview_present:
        score -= 30.0
        weighted.append((
            "AI Overview/onebox answers this query in-SERP (~83% zero-click) — even a #1 "
            "rank bleeds most of its clicks.", 30.0))

    if s.top_incumbent_da > 40:
        pen = min(40.0, (s.top_incumbent_da - 40) * 0.7)
        score -= pen
        weighted.append((
            f"Entrenched incumbent (DA {s.top_incumbent_da}) in the top 5 — a link-equity "
            f"wall a zero-authority domain can't out-rank.", pen))

    if s.intent == Intent.TRANSACTIONAL_TOOL:
        score -= 15.0
        weighted.append((
            "Transactional-tool intent — low impressions/session and weak ad-context match "
            "(low RPM), and these queries are the most AI-Overview-cannibalized.", 15.0))

    if s.content_uniqueness < UNIQUENESS_FLOOR:
        pen = (UNIQUENESS_FLOOR - s.content_uniqueness) * 40.0
        score -= pen
        weighted.append((
            f"Content uniqueness {s.content_uniqueness:.2f} is below the {UNIQUENESS_FLOOR:.2f} "
            f"floor — derivative pages risk the not-indexed verdict.", pen))

    if s.domain_age_months < SANDBOX_MONTHS:
        pen = min(20.0, (SANDBOX_MONTHS - s.domain_age_months) * 1.5)
        score -= pen
        weighted.append((
            f"New domain ({s.domain_age_months} mo) is still in the ranking sandbox "
            f"(3-12 months, longer for YMYL).", pen))

    if s.has_proprietary_data:
        score += 20.0
        weighted.append((
            "Proprietary/computed data — Google's 'rich-dataset programs' survived the "
            "scaled-content filtering. This is the strongest durable moat.", -20.0))

    if s.has_named_author:
        score += 8.0
        weighted.append((
            "Named real-name author present — adds an E-E-A-T trust signal.", -8.0))

    score = max(0.0, min(100.0, score))
    reasons = [text for text, _ in sorted(weighted, key=lambda w: w[1], reverse=True)]

    if score >= BUILD_THRESHOLD:
        verdict = Verdict.BUILD
    elif score >= FUNNEL_THRESHOLD:
        verdict = Verdict.FUNNEL_ONLY
    else:
        verdict = Verdict.DONT_BUILD

    return ScoreResult(s.query, round(score, 1), verdict, reasons, None)


def score_batch(signals) -> list[ScoreResult]:
    return [score_query(s) for s in signals]
