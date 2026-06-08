"""Live-SERP auto-fetch: fill in the signals automatically instead of typing them.

PLAIN ENGLISH: scorer.py needs a few facts about each query — does Google show an
AI Overview? how strong is the top competitor? This file goes and *looks those up*
for you from a real Google search, so you don't have to fill them in by hand.

Design notes:
  * The page-about-YOU facts (content_uniqueness, has_named_author, has_proprietary_data,
    domain_age_months) CANNOT come from a search — they're about your own page, so you
    still supply those. Everything else is fetched.
  * Network code lives ONLY inside each provider's .fetch(). Everything else is pure
    functions, so the tests run fully offline with a fake provider — no API keys needed.
  * Pure standard library (urllib + json), so there's still nothing to pip install.

Providers (pick via env vars):
  * SERPER_API_KEY      -> Serper.dev      (cheap, 2,500 free credits; no true AI Overview,
                                            so we approximate it with the featured snippet)
  * SERPAPI_KEY         -> SerpApi         (has a real `ai_overview` field; 250 free/month)
  * OPENPAGERANK_API_KEY-> Open PageRank   (free domain-authority 0-10, we scale to 0-100)
  * (no keys)           -> offline fallback: a built-in list of well-known big domains
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from .signals import Intent, QuerySignals


# ----------------------------------------------------------------------------
# A simple container for what we learned from one Google search.
# ----------------------------------------------------------------------------
@dataclass
class SerpResult:
    query: str
    ai_overview_present: bool                       # did Google show an AI Overview (or, for Serper, a featured snippet)?
    answer_box_present: bool                        # did Google show a featured-snippet answer box?
    organic_domains: list = field(default_factory=list)  # the normal blue-link domains, best rank first
    raw: dict = field(default_factory=dict)         # the untouched API response, in case you want more
    source: str = ""                                # which provider produced this ("serper" / "serpapi" / ...)


# ----------------------------------------------------------------------------
# Small helpers (pure -> easy to test).
# ----------------------------------------------------------------------------
def _domain(url: str) -> str:
    """Turn a full URL into a bare domain. 'https://www.apple.com/x' -> 'apple.com'."""
    try:
        net = urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return ""
    if net.startswith("www."):
        net = net[4:]
    return net


def _registrable(domain: str) -> str:
    """Reduce a host to its last two labels: 'en.wikipedia.org' -> 'wikipedia.org'.

    (A simple heuristic — it doesn't know about 'co.uk'-style domains, which is fine
    for an approximate authority lookup.)
    """
    parts = [p for p in domain.split(".") if p]
    return ".".join(parts[-2:]) if len(parts) >= 2 else domain


# These two functions translate each provider's raw JSON into our tidy SerpResult.
def parse_serper(raw: dict, query: str) -> SerpResult:
    """Read Serper.dev's response shape (organic[].link, answerBox)."""
    domains = []
    for o in raw.get("organic") or []:
        d = _domain(o.get("link", ""))
        if d:
            domains.append(d)
    answer_box = bool(raw.get("answerBox"))
    # Serper does NOT expose Google's AI Overview in 2026; the featured snippet
    # (answerBox) is the closest "Google answered it at the top" signal we have.
    return SerpResult(query, answer_box, answer_box, domains, raw, "serper")


def parse_serpapi(raw: dict, query: str) -> SerpResult:
    """Read SerpApi's response shape (organic_results[].link, ai_overview, answer_box)."""
    domains = []
    for o in raw.get("organic_results") or []:
        d = _domain(o.get("link", ""))
        if d:
            domains.append(d)
    # Presence of the `ai_overview` key (even when "deferred" behind a page_token)
    # means Google showed an AI Overview for this query — that's all we need to flag it.
    ai = bool(raw.get("ai_overview"))
    answer_box = bool(raw.get("answer_box"))
    return SerpResult(query, ai, answer_box, domains, raw, "serpapi")


# ----------------------------------------------------------------------------
# SERP providers. Only .fetch() touches the network.
# ----------------------------------------------------------------------------
class SerperProvider:
    """Live Google results via Serper.dev (POST + X-API-KEY header)."""

    ENDPOINT = "https://google.serper.dev/search"

    def __init__(self, api_key: str | None = None, gl: str = "us", hl: str = "en", num: int = 10, timeout: int = 20):
        self.api_key = api_key or os.environ.get("SERPER_API_KEY", "")
        self.gl, self.hl, self.num, self.timeout = gl, hl, num, timeout

    def fetch(self, query: str) -> SerpResult:
        body = json.dumps({"q": query, "gl": self.gl, "hl": self.hl, "num": self.num}).encode()
        req = urllib.request.Request(
            self.ENDPOINT, data=body,
            headers={"X-API-KEY": self.api_key, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            raw = json.loads(r.read().decode())
        return parse_serper(raw, query)


class SerpApiProvider:
    """Live Google results via SerpApi (GET search.json). Has a real ai_overview field."""

    ENDPOINT = "https://serpapi.com/search.json"

    def __init__(self, api_key: str | None = None, gl: str = "us", hl: str = "en", num: int = 10, timeout: int = 20):
        self.api_key = api_key or os.environ.get("SERPAPI_KEY", "")
        self.gl, self.hl, self.num, self.timeout = gl, hl, num, timeout

    def fetch(self, query: str) -> SerpResult:
        params = {
            "engine": "google", "q": query, "api_key": self.api_key,
            "google_domain": "google.com", "gl": self.gl, "hl": self.hl, "num": str(self.num),
        }
        url = self.ENDPOINT + "?" + urllib.parse.urlencode(params)
        with urllib.request.urlopen(url, timeout=self.timeout) as r:
            raw = json.loads(r.read().decode())
        # We only need to KNOW an AI Overview exists, not its text, so we skip the
        # second "deferred page_token" call SerpApi sometimes requires.
        return parse_serpapi(raw, query)


class StaticSerpProvider:
    """A fake provider for tests / offline use: hand it canned SerpResults by query."""

    def __init__(self, results: dict):
        self.results = results

    def fetch(self, query: str) -> SerpResult:
        if query not in self.results:
            raise KeyError(f"no static SERP configured for {query!r}")
        return self.results[query]


# ----------------------------------------------------------------------------
# Domain-authority estimators (how entrenched is the strongest competitor?).
# ----------------------------------------------------------------------------
# Last-resort offline scores for famous domains, so the tool still flags strong
# incumbents with no API key and no network at all. Approximate, on purpose.
_GIANTS = {
    "google.com": 100, "youtube.com": 99, "linkedin.com": 98, "microsoft.com": 98,
    "wikipedia.org": 97, "amazon.com": 96, "apple.com": 96, "github.com": 96,
    "facebook.com": 96, "reddit.com": 95, "nytimes.com": 94, "forbes.com": 93,
    "stackoverflow.com": 93, "investopedia.com": 92, "medium.com": 90, "quora.com": 90,
    "healthline.com": 90, "webmd.com": 90, "nerdwallet.com": 88, "calculator.net": 86,
    "omnicalculator.com": 85, "ilovepdf.com": 84, "smallpdf.com": 84, "cleartax.in": 82,
}


class StaticAuthority:
    """Offline, zero-config authority: known big domains score high, everything else is unknown."""

    def __init__(self, extra: dict | None = None):
        self.table = dict(_GIANTS)
        if extra:
            self.table.update(extra)

    def domain_authority(self, domain: str):
        domain = domain.lower()
        if domain.startswith("www."):
            domain = domain[4:]
        for known, score in self.table.items():
            # match the domain itself OR any subdomain of it (en.wikipedia.org -> wikipedia.org)
            if domain == known or domain.endswith("." + known):
                return score
        return None  # unknown -> None (NOT 0), so we don't mislabel "unknown" as "weak"

    def authorities(self, domains) -> dict:
        return {d: self.domain_authority(d) for d in domains}


class OpenPageRankAuthority:
    """Free online authority via Open PageRank (0-10 -> scaled to 0-100). Falls back when unknown."""

    ENDPOINT = "https://openpagerank.com/api/v1.0/getPageRank"

    def __init__(self, api_key: str | None = None, fallback=None, timeout: int = 20):
        self.api_key = api_key or os.environ.get("OPENPAGERANK_API_KEY", "")
        self.fallback = fallback or StaticAuthority()
        self.timeout = timeout

    @staticmethod
    def parse_response(data: dict) -> dict:
        """Turn Open PageRank JSON into {domain: 0-100 score or None}. Pure -> testable."""
        out = {}
        for item in data.get("response", []):
            dom = item.get("domain")
            if not dom:
                continue
            if item.get("status_code") == 200:
                opr10 = float(item.get("page_rank_decimal") or 0)   # 0.0 - 10.0
                out[dom] = max(0, min(100, round(opr10 * 10)))       # -> 0 - 100
            else:
                out[dom] = None  # e.g. 404 "Domain not found"
        return out

    def authorities(self, domains) -> dict:
        # Open PageRank works at the registrable-domain level (wikipedia.org, not en.wikipedia.org).
        reg = {d: _registrable(d) for d in domains}
        unique = sorted(set(reg.values()))
        qs = urllib.parse.urlencode([("domains[]", d) for d in unique])
        req = urllib.request.Request(self.ENDPOINT + "?" + qs, headers={"API-OPR": self.api_key})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            scores = self.parse_response(json.loads(r.read().decode()))
        out = {}
        for original, registrable in reg.items():
            score = scores.get(registrable)
            if score is None:  # unknown to Open PageRank -> try the offline fallback
                score = self.fallback.domain_authority(original)
            out[original] = score
        return out

    def domain_authority(self, domain: str):
        return self.authorities([domain]).get(domain)


# ----------------------------------------------------------------------------
# Tiny keyword heuristics for the two facts a search can't directly tell us.
# You can always override these by passing is_ymyl / intent explicitly.
# ----------------------------------------------------------------------------
# YMYL = "Your Money or Your Life" (money / health / law) — Google judges these strictly.
_YMYL_RE = re.compile(
    r"\b(loan|mortgage|tax|gst|vat|insurance|invest(ing|ment)?|stock|option|salary|"
    r"retire(ment)?|crypto|refinance|credit|debt|401k|ira|pension|income|emi|cpf|"
    r"bmi|calorie|pregnan\w*|dose|dosage|medical|symptom|diet|cholesterol|health|"
    r"legal|lawsuit|custody|visa|immigration|divorce)\b",
    re.IGNORECASE,
)
_TOOL_RE = re.compile(r"\b(calculator|calculate|converter|convert|generator|formatter|estimator)\b", re.IGNORECASE)
_COMMERCIAL_RE = re.compile(r"\b(best|vs|versus|review(s)?|cheapest|alternatives?|compare|comparison)\b", re.IGNORECASE)


def infer_ymyl(query: str) -> bool:
    return bool(_YMYL_RE.search(query))


def infer_intent(query: str) -> Intent:
    if _TOOL_RE.search(query):
        return Intent.TRANSACTIONAL_TOOL
    if _COMMERCIAL_RE.search(query):
        return Intent.COMMERCIAL
    return Intent.INFORMATIONAL


# ----------------------------------------------------------------------------
# The main entry point: query in -> fully-filled QuerySignals out.
# ----------------------------------------------------------------------------
def signals_from_serp(
    query: str,
    *,
    serp,                       # any object with .fetch(query) -> SerpResult
    authority=None,             # any object with .authorities(domains) -> {domain: score|None}
    content_uniqueness: float = 0.5,
    has_named_author: bool = False,
    has_proprietary_data: bool = False,
    domain_age_months: int = 0,
    is_ymyl=None,               # None -> guess from the query words
    intent=None,                # None -> guess from the query words
    top_k: int = 5,             # how many top results to consider "the incumbents"
) -> QuerySignals:
    """Look up the SERP-derived facts, combine with your page facts, return QuerySignals."""
    authority = authority or StaticAuthority()
    result = serp.fetch(query)

    # Strongest competitor among the top results = our "incumbent wall" signal.
    top_domains = result.organic_domains[:top_k]
    known_scores = [v for v in authority.authorities(top_domains).values() if v is not None]
    top_incumbent_da = max(known_scores) if known_scores else 0

    if is_ymyl is None:
        is_ymyl = infer_ymyl(query)
    if intent is None:
        intent = infer_intent(query)

    return QuerySignals(
        query=query,
        ai_overview_present=result.ai_overview_present,
        top_incumbent_da=top_incumbent_da,
        content_uniqueness=content_uniqueness,
        is_ymyl=is_ymyl,
        has_named_author=has_named_author,
        has_proprietary_data=has_proprietary_data,
        intent=intent,
        domain_age_months=domain_age_months,
    )


# ----------------------------------------------------------------------------
# Build providers from environment variables (so keys never live in the code).
# ----------------------------------------------------------------------------
def serp_provider_from_env(env=None):
    """Return a SERP provider based on which API key is set, or None if neither is."""
    env = os.environ if env is None else env
    if env.get("SERPAPI_KEY"):            # prefer SerpApi (it has true AI Overview data)
        return SerpApiProvider(env["SERPAPI_KEY"])
    if env.get("SERPER_API_KEY"):
        return SerperProvider(env["SERPER_API_KEY"])
    return None


def authority_provider_from_env(env=None):
    """Open PageRank if a key is set (with offline fallback), else the offline list."""
    env = os.environ if env is None else env
    if env.get("OPENPAGERANK_API_KEY"):
        return OpenPageRankAuthority(env["OPENPAGERANK_API_KEY"], fallback=StaticAuthority())
    return StaticAuthority()
