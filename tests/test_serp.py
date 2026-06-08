"""Offline tests for the live-SERP auto-fetch. No network, no API keys — we feed
canned API responses to the pure parser functions and a fake provider to the rest."""
import os
import tempfile
import unittest

from index_survival_gate import (
    Intent,
    OpenPageRankAuthority,
    SerpResult,
    StaticAuthority,
    StaticSerpProvider,
    Verdict,
    infer_intent,
    infer_ymyl,
    parse_serpapi,
    parse_serper,
    signals_from_serp,
)
from index_survival_gate.cli import run
from index_survival_gate.serp import _domain, _registrable

# --- canned API responses (trimmed from the real shapes the research turned up) ---

SERPER_RAW = {
    "organic": [
        {"link": "https://www.apple.com/", "position": 1},
        {"link": "https://en.wikipedia.org/wiki/Apple_Inc.", "position": 2},
    ],
    "answerBox": {"snippet": "Apple Inc. is ...", "link": "https://en.wikipedia.org/..."},
}

SERPAPI_RAW_WITH_AIO = {
    "ai_overview": {"text_blocks": [{"type": "paragraph", "snippet": "ART is ..."}]},
    "organic_results": [
        {"position": 1, "link": "https://source.android.com/docs/core/runtime"},
        {"position": 2, "link": "https://en.wikipedia.org/wiki/Android_Runtime"},
    ],
    "answer_box": {"answer": "ART is the managed runtime"},
}

SERPAPI_RAW_NO_AIO = {
    "organic_results": [{"position": 1, "link": "https://example.com/page"}],
}

OPR_RAW = {
    "status_code": 200,
    "response": [
        {"status_code": 200, "page_rank_decimal": 10, "rank": "6", "domain": "google.com"},
        {"status_code": 200, "page_rank_decimal": 7.63, "rank": "40", "domain": "apple.com"},
        {"status_code": 404, "error": "Domain not found", "page_rank_decimal": 0, "domain": "unknown.xyz"},
    ],
    "last_updated": "28th Mar 2026",
}


class HelperTests(unittest.TestCase):
    def test_domain_strips_scheme_and_www(self):
        self.assertEqual(_domain("https://www.apple.com/store"), "apple.com")
        self.assertEqual(_domain("http://en.wikipedia.org/wiki/X"), "en.wikipedia.org")
        self.assertEqual(_domain("not a url"), "")

    def test_registrable_reduces_to_two_labels(self):
        self.assertEqual(_registrable("en.wikipedia.org"), "wikipedia.org")
        self.assertEqual(_registrable("apple.com"), "apple.com")


class ParserTests(unittest.TestCase):
    def test_parse_serper(self):
        r = parse_serper(SERPER_RAW, "apple inc")
        self.assertEqual(r.organic_domains, ["apple.com", "en.wikipedia.org"])
        self.assertTrue(r.answer_box_present)
        self.assertTrue(r.ai_overview_present)  # Serper proxies AIO via the answer box
        self.assertEqual(r.source, "serper")

    def test_parse_serpapi_with_ai_overview(self):
        r = parse_serpapi(SERPAPI_RAW_WITH_AIO, "android runtime art")
        self.assertTrue(r.ai_overview_present)
        self.assertTrue(r.answer_box_present)
        self.assertEqual(r.organic_domains, ["source.android.com", "en.wikipedia.org"])

    def test_parse_serpapi_without_ai_overview(self):
        r = parse_serpapi(SERPAPI_RAW_NO_AIO, "obscure query")
        self.assertFalse(r.ai_overview_present)
        self.assertFalse(r.answer_box_present)


class AuthorityTests(unittest.TestCase):
    def test_static_authority_matches_subdomains_and_unknowns(self):
        a = StaticAuthority()
        self.assertEqual(a.domain_authority("en.wikipedia.org"), 97)  # subdomain of wikipedia.org
        self.assertEqual(a.domain_authority("apple.com"), 96)
        self.assertIsNone(a.domain_authority("some-random-blog.xyz"))  # unknown -> None, not 0

    def test_open_pagerank_parser_scales_and_flags_unknown(self):
        scores = OpenPageRankAuthority.parse_response(OPR_RAW)
        self.assertEqual(scores["google.com"], 100)   # 10.0 * 10
        self.assertEqual(scores["apple.com"], 76)      # 7.63 * 10 -> 76
        self.assertIsNone(scores["unknown.xyz"])       # 404 -> None


class HeuristicTests(unittest.TestCase):
    def test_infer_ymyl(self):
        self.assertTrue(infer_ymyl("mortgage payment calculator"))
        self.assertTrue(infer_ymyl("bmi calculator for adults"))
        self.assertFalse(infer_ymyl("history of the roman empire"))

    def test_infer_intent(self):
        self.assertEqual(infer_intent("mortgage payment calculator"), Intent.TRANSACTIONAL_TOOL)
        self.assertEqual(infer_intent("pdf to word converter"), Intent.TRANSACTIONAL_TOOL)
        self.assertEqual(infer_intent("best moomoo vs ibkr"), Intent.COMMERCIAL)
        self.assertEqual(infer_intent("how to bake sourdough bread"), Intent.INFORMATIONAL)


class SignalsFromSerpTests(unittest.TestCase):
    def test_builds_signals_from_fake_serp(self):
        provider = StaticSerpProvider({
            "q1": SerpResult("q1", ai_overview_present=True, answer_box_present=True,
                             organic_domains=["en.wikipedia.org", "calculator.net"]),
        })
        sig = signals_from_serp(
            "q1", serp=provider, authority=StaticAuthority(),
            content_uniqueness=0.9, has_named_author=True, has_proprietary_data=True,
            domain_age_months=18,
        )
        self.assertTrue(sig.ai_overview_present)
        self.assertEqual(sig.top_incumbent_da, 97)         # strongest of wikipedia(97)/calculator.net(86)
        self.assertEqual(sig.intent, Intent.INFORMATIONAL) # "q1" has no tool/commercial words
        self.assertFalse(sig.is_ymyl)
        # page-about-you facts are passed through untouched
        self.assertEqual(sig.content_uniqueness, 0.9)
        self.assertTrue(sig.has_proprietary_data)

    def test_unknown_incumbents_yield_zero_da(self):
        provider = StaticSerpProvider({
            "niche": SerpResult("niche", False, False, ["tiny-blog-123.xyz", "another-unknown.io"]),
        })
        sig = signals_from_serp("niche", serp=provider, authority=StaticAuthority())
        self.assertEqual(sig.top_incumbent_da, 0)  # nothing recognized -> 0, not a crash


class CliFetchPathTests(unittest.TestCase):
    """The CLI's --fetch path, exercised offline by injecting a fake provider into run()."""

    def test_run_with_injected_provider_enriches_rows(self):
        # CSV has ONLY page-about-you columns + query; SERP facts must be fetched.
        body = (
            "query,content_uniqueness,has_named_author,has_proprietary_data,domain_age_months\n"
            "q1,0.9,true,true,18\n"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="") as fh:
            fh.write(body)
            path = fh.name
        try:
            provider = StaticSerpProvider({
                "q1": SerpResult("q1", ai_overview_present=True, answer_box_present=True,
                                 organic_domains=["en.wikipedia.org"]),
            })
            results = run(path, serp=provider, authority=StaticAuthority())
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].query, "q1")
            # Hand-computed: 100 -30(AIO) -39.9(wiki DA97) +20(proprietary) +8(author) = 58.1 -> FUNNEL_ONLY
            self.assertEqual(results[0].verdict, Verdict.FUNNEL_ONLY)
            self.assertAlmostEqual(results[0].score, 58.1, places=1)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
