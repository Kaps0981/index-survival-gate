"""The scoring rubric — the "brain" of the tool.

PLAIN ENGLISH: This file takes the facts about a page idea (from signals.py) and
turns them into a score out of 100 plus a traffic-light verdict. Think of it like
a teacher grading a test: start at 100, subtract points for problems, add points
for strengths, then assign a final grade.

The rules below come from real, painful experience: cheaply-made pages on a brand
new website tend to get "crawled and then ignored" by Google. So the worst
combinations get an automatic fail.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .signals import Intent, QuerySignals, Verdict

# These are the "settings dials". Putting them at the top (instead of hiding them
# deep in the code) means you can tune the tool without hunting around.
SANDBOX_MONTHS = 12        # Google distrusts a website until it's about a year old
UNIQUENESS_FLOOR = 0.70    # below 0.70 originality, a page starts to look copy-paste-ish
BUILD_THRESHOLD = 60.0     # score 60+ = green light
FUNNEL_THRESHOLD = 35.0    # score 35-59 = yellow; below 35 = red


# A small container to hold the RESULT for one page idea (the answer we hand back).
@dataclass
class ScoreResult:
    query: str                                   # which page idea this is about
    score: float                                 # the final 0-100 grade
    verdict: Verdict                             # the traffic light (BUILD / FUNNEL_ONLY / DONT_BUILD)
    reasons: list = field(default_factory=list)  # explanations, biggest problem first
    hard_gate: str | None = None                 # filled in only if an "automatic fail" rule triggered

    # A helper that flattens this result into a simple dictionary (handy for tables/exports).
    def as_row(self) -> dict:
        return {
            "query": self.query,
            "verdict": self.verdict.value,
            "score": self.score,
            "top_reason": self.reasons[0] if self.reasons else "",  # the first (biggest) reason, if any
            "hard_gate": self.hard_gate or "",
        }


# This is the main function: give it ONE page idea, it returns ONE graded result.
def score_query(s: QuerySignals) -> ScoreResult:
    """Grade a single page idea. The two 'hard gates' below are automatic fails."""

    # --- HARD GATE 1: thin/copy-paste-ish page on a brand-new website. ---
    # This is the exact combo that gets "crawled - currently not indexed" (Google
    # looks at it, then refuses to show it). No point scoring it — it's a guaranteed fail.
    if s.content_uniqueness < 0.30 and s.domain_age_months < SANDBOX_MONTHS:
        return ScoreResult(
            s.query, 0.0, Verdict.DONT_BUILD,
            ["Thin/derivative content on a young domain — the exact 'Crawled - currently "
             "not indexed' pattern. Add unique/computed data and real depth, or publish on "
             "an aged domain."],
            hard_gate="thin_content_new_domain",
        )
    # --- HARD GATE 2: a money/health/law page with no named expert, on a new site. ---
    # Google demands real expertise for those topics. Without it, it won't rank. Auto-fail.
    if s.is_ymyl and not s.has_named_author and s.domain_age_months < SANDBOX_MONTHS:
        return ScoreResult(
            s.query, 5.0, Verdict.DONT_BUILD,
            ["YMYL query with no named author on a young domain — fails the E-E-A-T wall "
             "(~24% of YMYL ranking weight). Add a credentialed real-name author or avoid YMYL."],
            hard_gate="ymyl_no_authority",
        )

    # --- If we get here, no automatic fail. Now we grade by points. ---
    score = 100.0  # everyone starts with a perfect score...

    # `weighted` collects (explanation, points) pairs as we go. A POSITIVE number
    # means it HURT the page (subtracted points); a NEGATIVE number means it HELPED.
    # We collect them so we can later show the biggest problems first.
    weighted: list[tuple[str, float]] = []

    # PROBLEM: Google already answers this itself at the top, so almost nobody clicks you.
    if s.ai_overview_present:
        score -= 30.0
        weighted.append((
            "AI Overview/onebox answers this query in-SERP (~83% zero-click) — even a #1 "
            "rank bleeds most of its clicks.", 30.0))

    # PROBLEM: a famous, established website already owns this topic (DA over 40).
    # The more famous it is, the more points we subtract (capped at 40).
    if s.top_incumbent_da > 40:
        pen = min(40.0, (s.top_incumbent_da - 40) * 0.7)  # `min(a, b)` = the smaller of the two = the cap
        score -= pen
        weighted.append((
            f"Entrenched incumbent (DA {s.top_incumbent_da}) in the top 5 — a link-equity "
            f"wall a zero-authority domain can't out-rank.", pen))

    # PROBLEM: "calculator/converter" pages — people grab the number and leave, so ads barely earn.
    if s.intent == Intent.TRANSACTIONAL_TOOL:
        score -= 15.0
        weighted.append((
            "Transactional-tool intent — low impressions/session and weak ad-context match "
            "(low RPM), and these queries are the most AI-Overview-cannibalized.", 15.0))

    # PROBLEM: the page isn't original enough. The further below the 0.70 floor, the bigger the hit.
    if s.content_uniqueness < UNIQUENESS_FLOOR:
        pen = (UNIQUENESS_FLOOR - s.content_uniqueness) * 40.0
        score -= pen
        weighted.append((
            f"Content uniqueness {s.content_uniqueness:.2f} is below the {UNIQUENESS_FLOOR:.2f} "
            f"floor — derivative pages risk the not-indexed verdict.", pen))

    # PROBLEM: the website is still new (under a year). Newer = bigger penalty (capped at 20).
    if s.domain_age_months < SANDBOX_MONTHS:
        pen = min(20.0, (SANDBOX_MONTHS - s.domain_age_months) * 1.5)
        score -= pen
        weighted.append((
            f"New domain ({s.domain_age_months} mo) is still in the ranking sandbox "
            f"(3-12 months, longer for YMYL).", pen))

    # STRENGTH: you have special data nobody else has. This is the biggest plus (+20).
    if s.has_proprietary_data:
        score += 20.0
        weighted.append((
            "Proprietary/computed data — Google's 'rich-dataset programs' survived the "
            "scaled-content filtering. This is the strongest durable moat.", -20.0))

    # STRENGTH: a real, named expert wrote it (+8). Builds trust with Google.
    if s.has_named_author:
        score += 8.0
        weighted.append((
            "Named real-name author present — adds an E-E-A-T trust signal.", -8.0))

    # Keep the score inside 0-100 (you can't go below 0 or above 100).
    # `max(0.0, ...)` floors it at 0; `min(100.0, ...)` caps it at 100.
    score = max(0.0, min(100.0, score))

    # Sort the explanations so the BIGGEST point-changes come first (most useful to see).
    # `sorted(..., reverse=True)` orders from largest number to smallest.
    reasons = [text for text, _ in sorted(weighted, key=lambda w: w[1], reverse=True)]

    # Turn the final number into a traffic light.
    if score >= BUILD_THRESHOLD:
        verdict = Verdict.BUILD
    elif score >= FUNNEL_THRESHOLD:
        verdict = Verdict.FUNNEL_ONLY
    else:
        verdict = Verdict.DONT_BUILD

    # `round(score, 1)` keeps one decimal place (e.g. 53.5 instead of 53.499999).
    return ScoreResult(s.query, round(score, 1), verdict, reasons, None)


# Convenience: grade a whole LIST of page ideas at once and return a list of results.
def score_batch(signals) -> list[ScoreResult]:
    return [score_query(s) for s in signals]  # this is a "list comprehension" = a one-line loop
