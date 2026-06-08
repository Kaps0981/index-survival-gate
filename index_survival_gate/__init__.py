"""index-survival-gate — score programmatic-SEO pages before you build them.

The honest version of the "11 AI agents build 1,000 tools" playbook: a pre-flight
gate that tells you which queries will actually index and rank in 2026, encoding
the failure modes that are easy to walk into (the "Crawled - currently not indexed"
content-quality verdict, the YMYL E-E-A-T wall, AI-Overview zero-click cannibalization).
"""
from .signals import QuerySignals, Intent, Verdict
from .scorer import ScoreResult, score_query, score_batch

__all__ = [
    "QuerySignals",
    "Intent",
    "Verdict",
    "ScoreResult",
    "score_query",
    "score_batch",
]
__version__ = "0.1.0"
