import unittest

from index_survival_gate import (
    Intent,
    QuerySignals,
    Verdict,
    score_batch,
    score_query,
)


class HardGateTests(unittest.TestCase):
    def test_thin_content_on_new_domain_is_dont_build(self):
        s = QuerySignals(
            query="pdf to word converter",
            content_uniqueness=0.20,
            domain_age_months=3,
            intent=Intent.TRANSACTIONAL_TOOL,
        )
        r = score_query(s)
        self.assertEqual(r.verdict, Verdict.DONT_BUILD)
        self.assertEqual(r.hard_gate, "thin_content_new_domain")
        self.assertEqual(r.score, 0.0)
        self.assertIn("not indexed", r.reasons[0])

    def test_ymyl_without_author_on_new_domain_is_dont_build(self):
        s = QuerySignals(
            query="mortgage payment calculator",
            is_ymyl=True,
            has_named_author=False,
            content_uniqueness=0.80,  # high enough to clear the thin-content gate
            domain_age_months=4,
        )
        r = score_query(s)
        self.assertEqual(r.verdict, Verdict.DONT_BUILD)
        self.assertEqual(r.hard_gate, "ymyl_no_authority")

    def test_ymyl_gate_does_not_fire_once_domain_is_aged(self):
        s = QuerySignals(
            query="mortgage payment calculator",
            is_ymyl=True,
            has_named_author=False,
            content_uniqueness=0.80,
            domain_age_months=18,  # past the sandbox
        )
        r = score_query(s)
        self.assertIsNone(r.hard_gate)


class ScoreTests(unittest.TestCase):
    def test_proprietary_data_named_author_aged_domain_is_build(self):
        s = QuerySignals(
            query="covered call annualized yield (live chains)",
            ai_overview_present=False,
            top_incumbent_da=30,
            content_uniqueness=0.90,
            is_ymyl=True,
            has_named_author=True,
            has_proprietary_data=True,
            intent=Intent.TRANSACTIONAL_TOOL,
            domain_age_months=18,
        )
        r = score_query(s)
        self.assertEqual(r.verdict, Verdict.BUILD)
        self.assertIsNone(r.hard_gate)
        self.assertGreaterEqual(r.score, 60.0)

    def test_aio_plus_strong_incumbent_is_funnel_only(self):
        s = QuerySignals(
            query="best moomoo vs ibkr for singapore options",
            ai_overview_present=True,
            top_incumbent_da=75,
            content_uniqueness=0.80,
            has_named_author=True,
            intent=Intent.COMMERCIAL,
            domain_age_months=18,
        )
        r = score_query(s)
        self.assertEqual(r.verdict, Verdict.FUNNEL_ONLY)
        # AI Overview is the single biggest drag => surfaced first.
        self.assertIn("AI Overview", r.reasons[0])

    def test_commodity_converter_against_giant_is_dont_build(self):
        s = QuerySignals(
            query="unit converter",
            ai_overview_present=True,
            top_incumbent_da=95,
            content_uniqueness=0.50,
            intent=Intent.TRANSACTIONAL_TOOL,
            domain_age_months=24,
        )
        r = score_query(s)
        self.assertEqual(r.verdict, Verdict.DONT_BUILD)
        self.assertIsNone(r.hard_gate)  # earned it on score, not a hard gate

    def test_proprietary_data_flips_funnel_to_build(self):
        base = QuerySignals(
            query="x",
            ai_overview_present=True,
            top_incumbent_da=50,
            content_uniqueness=0.65,
            intent=Intent.TRANSACTIONAL_TOOL,
            domain_age_months=12,
        )
        with_data = QuerySignals(
            query="x",
            ai_overview_present=True,
            top_incumbent_da=50,
            content_uniqueness=0.65,
            has_proprietary_data=True,
            intent=Intent.TRANSACTIONAL_TOOL,
            domain_age_months=12,
        )
        r_base = score_query(base)
        r_data = score_query(with_data)
        self.assertEqual(r_base.verdict, Verdict.FUNNEL_ONLY)
        self.assertEqual(r_data.verdict, Verdict.BUILD)
        self.assertGreater(r_data.score, r_base.score)

    def test_score_is_clamped_to_0_100(self):
        for r in score_batch(
            [
                QuerySignals(query="floor", ai_overview_present=True, top_incumbent_da=100,
                             content_uniqueness=0.0 + 0.30, intent=Intent.TRANSACTIONAL_TOOL,
                             domain_age_months=0),
                QuerySignals(query="ceiling", has_proprietary_data=True, has_named_author=True,
                             content_uniqueness=1.0, domain_age_months=60, top_incumbent_da=0),
            ]
        ):
            self.assertGreaterEqual(r.score, 0.0)
            self.assertLessEqual(r.score, 100.0)


class ValidationTests(unittest.TestCase):
    def test_uniqueness_out_of_range_raises(self):
        with self.assertRaises(ValueError):
            QuerySignals(query="x", content_uniqueness=1.5)

    def test_da_out_of_range_raises(self):
        with self.assertRaises(ValueError):
            QuerySignals(query="x", top_incumbent_da=150)
        with self.assertRaises(ValueError):
            QuerySignals(query="x", top_incumbent_da=-1)

    def test_negative_domain_age_raises(self):
        with self.assertRaises(ValueError):
            QuerySignals(query="x", domain_age_months=-2)

    def test_string_intent_is_coerced(self):
        s = QuerySignals(query="x", intent="transactional_tool")
        self.assertEqual(s.intent, Intent.TRANSACTIONAL_TOOL)


if __name__ == "__main__":
    unittest.main()
