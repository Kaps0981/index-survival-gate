import os
import tempfile
import unittest

from index_survival_gate.cli import _to_bool, format_table, main, row_to_signals, run
from index_survival_gate.signals import Intent, Verdict

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples", "queries.csv")

CSV_HEADER = (
    "query,ai_overview_present,top_incumbent_da,content_uniqueness,is_ymyl,"
    "has_named_author,has_proprietary_data,intent,domain_age_months,search_volume,estimated_rpm\n"
)


class BoolParsingTests(unittest.TestCase):
    def test_truthy(self):
        for v in ("1", "true", "TRUE", "Yes", "y", " t "):
            self.assertTrue(_to_bool(v))

    def test_falsy(self):
        for v in ("0", "false", "No", "n", "", "  "):
            self.assertFalse(_to_bool(v))

    def test_invalid_raises(self):
        with self.assertRaises(ValueError):
            _to_bool("maybe")


class RowMappingTests(unittest.TestCase):
    def test_row_to_signals_defaults_and_coercion(self):
        row = {"query": "  json formatter  ", "intent": "transactional_tool"}
        s = row_to_signals(row)
        self.assertEqual(s.query, "json formatter")
        self.assertEqual(s.intent, Intent.TRANSACTIONAL_TOOL)
        self.assertFalse(s.ai_overview_present)
        self.assertEqual(s.content_uniqueness, 0.5)  # default when blank/absent


class RunTests(unittest.TestCase):
    def test_examples_file_yields_all_three_verdicts(self):
        results = run(EXAMPLES)
        self.assertEqual(len(results), 5)
        verdicts = {r.verdict for r in results}
        self.assertEqual(
            verdicts, {Verdict.BUILD, Verdict.FUNNEL_ONLY, Verdict.DONT_BUILD}
        )

    def test_run_skips_blank_query_rows(self):
        body = CSV_HEADER + "valid query,false,10,0.9,false,true,true,informational,24,100,5\n" + \
            ",false,10,0.9,false,false,false,informational,24,100,5\n"
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="") as fh:
            fh.write(body)
            path = fh.name
        try:
            results = run(path)
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].query, "valid query")
        finally:
            os.unlink(path)

    def test_format_table_orders_worst_first_and_lists_every_query(self):
        results = run(EXAMPLES)
        table = format_table(results)
        lines = table.splitlines()
        self.assertTrue(lines[0].startswith("VERDICT"))
        # First data row must be a DONT_BUILD (worst verdicts surface first).
        first_data = lines[2]
        self.assertTrue(first_data.startswith("DONT_BUILD"))
        for r in results:
            self.assertIn(r.query, table)


class MainTests(unittest.TestCase):
    def test_main_returns_results_and_accepts_verbose(self):
        results = main([EXAMPLES, "--verbose"])
        self.assertEqual(len(results), 5)


if __name__ == "__main__":
    unittest.main()
