"""CLI: score a CSV of candidate queries before you generate the pages.

    python -m index_survival_gate examples/queries.csv
    python -m index_survival_gate examples/queries.csv --verbose
"""
from __future__ import annotations

import argparse
import csv

from .scorer import ScoreResult, score_query
from .signals import Intent, QuerySignals

_TRUE = {"1", "true", "yes", "y", "t"}
_FALSE = {"0", "false", "no", "n", "f", ""}

_VERDICT_ORDER = {"DONT_BUILD": 0, "FUNNEL_ONLY": 1, "BUILD": 2}


def _to_bool(value) -> bool:
    s = str(value).strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    raise ValueError(f"not a boolean: {value!r}")


def row_to_signals(row: dict) -> QuerySignals:
    """Map a CSV row (all strings) to QuerySignals, applying sane defaults."""
    return QuerySignals(
        query=row["query"].strip(),
        ai_overview_present=_to_bool(row.get("ai_overview_present", "false")),
        top_incumbent_da=int(row.get("top_incumbent_da") or 0),
        content_uniqueness=float(row.get("content_uniqueness") or 0.5),
        is_ymyl=_to_bool(row.get("is_ymyl", "false")),
        has_named_author=_to_bool(row.get("has_named_author", "false")),
        has_proprietary_data=_to_bool(row.get("has_proprietary_data", "false")),
        intent=Intent((row.get("intent") or "informational").strip().lower()),
        domain_age_months=int(row.get("domain_age_months") or 0),
        search_volume=int(row.get("search_volume") or 0),
        estimated_rpm=float(row.get("estimated_rpm") or 0),
    )


def run(path) -> list[ScoreResult]:
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        return [
            score_query(row_to_signals(r))
            for r in reader
            if (r.get("query") or "").strip()
        ]


def format_table(results) -> str:
    lines = [f"{'VERDICT':<12} {'SCORE':>6}  QUERY", "-" * 60]
    ordered = sorted(results, key=lambda r: (_VERDICT_ORDER[r.verdict.value], -r.score))
    for r in ordered:
        lines.append(f"{r.verdict.value:<12} {r.score:>6.1f}  {r.query}")
    return "\n".join(lines)


def main(argv=None) -> list[ScoreResult]:
    parser = argparse.ArgumentParser(
        prog="index-survival-gate",
        description="Score programmatic-SEO queries by index-survival likelihood before you build them.",
    )
    parser.add_argument("csv_path", help="CSV of query signals (see examples/queries.csv)")
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="print the single highest-leverage factor per query",
    )
    args = parser.parse_args(argv)

    results = run(args.csv_path)
    print(format_table(results))
    if args.verbose:
        print()
        for r in results:
            top = r.reasons[0] if r.reasons else "—"
            print(f"• {r.query}: {top}")
    return results


if __name__ == "__main__":
    main()
