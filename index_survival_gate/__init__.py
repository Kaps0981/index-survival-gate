"""index-survival-gate — score programmatic-SEO pages before you build them.

PLAIN ENGLISH: This `__init__.py` file is what makes the folder a Python "package"
(a bundle of code you can import). It also acts as the front door: it re-exports the
handful of names below so other code can write a clean `from index_survival_gate import
score_query` instead of digging into the individual files.

The big idea of the whole project: the honest version of the "11 AI agents build 1,000
tools" playbook. Before you generate a pile of pages, this checks which ones Google will
actually show people — and flags the failure modes that are easy to walk into (pages that
get "crawled and then ignored", the money/health/law expertise wall, and Google answering
the question itself at the top of the results).
"""
# Pull the key pieces up from the other files so they're easy to import.
from .signals import QuerySignals, Intent, Verdict
from .scorer import ScoreResult, score_query, score_batch
from .serp import (
    SerpResult,
    SerperProvider,
    SerpApiProvider,
    StaticSerpProvider,
    StaticAuthority,
    OpenPageRankAuthority,
    signals_from_serp,
    infer_ymyl,
    infer_intent,
    parse_serper,
    parse_serpapi,
    serp_provider_from_env,
    authority_provider_from_env,
)

# `__all__` lists the "public" names — what you get with `from index_survival_gate import *`.
__all__ = [
    "QuerySignals",
    "Intent",
    "Verdict",
    "ScoreResult",
    "score_query",
    "score_batch",
    # live-SERP auto-fetch
    "SerpResult",
    "SerperProvider",
    "SerpApiProvider",
    "StaticSerpProvider",
    "StaticAuthority",
    "OpenPageRankAuthority",
    "signals_from_serp",
    "infer_ymyl",
    "infer_intent",
    "parse_serper",
    "parse_serpapi",
    "serp_provider_from_env",
    "authority_provider_from_env",
]
__version__ = "0.1.0"  # the current version number of the package
