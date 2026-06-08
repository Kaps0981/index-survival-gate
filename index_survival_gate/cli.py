"""CLI = "Command-Line Interface".

PLAIN ENGLISH: This is the part you actually run in a terminal. It reads a
spreadsheet file (a CSV) where each row is one page idea, grades every row using
scorer.py, and prints a neat table of traffic lights. Example:

    python -m index_survival_gate examples/queries.csv
    python -m index_survival_gate examples/queries.csv --verbose
"""
from __future__ import annotations

import argparse  # Python's built-in helper for reading command-line options like --verbose
import csv       # Python's built-in reader for spreadsheet (.csv) files

from .scorer import ScoreResult, score_query
from .serp import authority_provider_from_env, serp_provider_from_env, signals_from_serp
from .signals import Intent, QuerySignals

# A CSV stores everything as text, so "true"/"false" arrive as words, not real booleans.
# These two sets list which words count as yes and which count as no.
_TRUE = {"1", "true", "yes", "y", "t"}
_FALSE = {"0", "false", "no", "n", "f", ""}

# Used to sort the output table so the worst verdicts (red lights) show up first.
_VERDICT_ORDER = {"DONT_BUILD": 0, "FUNNEL_ONLY": 1, "BUILD": 2}


# Turn a word like "Yes" or "false" into a real True/False. Complain if it's neither.
def _to_bool(value) -> bool:
    s = str(value).strip().lower()  # `.strip()` removes spaces; `.lower()` makes it lowercase
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    raise ValueError(f"not a boolean: {value!r}")


# Take ONE row of the spreadsheet (a dictionary of text) and build a QuerySignals from it.
# `row.get("x")` reads column "x"; the second argument is the default if that column is missing.
def row_to_signals(row: dict) -> QuerySignals:
    return QuerySignals(
        query=row["query"].strip(),
        ai_overview_present=_to_bool(row.get("ai_overview_present", "false")),
        # `int(...)` converts text like "85" to the number 85. `... or 0` fills in 0 if the cell is empty.
        top_incumbent_da=int(row.get("top_incumbent_da") or 0),
        content_uniqueness=float(row.get("content_uniqueness") or 0.5),  # `float` = a decimal number
        is_ymyl=_to_bool(row.get("is_ymyl", "false")),
        has_named_author=_to_bool(row.get("has_named_author", "false")),
        has_proprietary_data=_to_bool(row.get("has_proprietary_data", "false")),
        intent=Intent((row.get("intent") or "informational").strip().lower()),
        domain_age_months=int(row.get("domain_age_months") or 0),
        search_volume=int(row.get("search_volume") or 0),
        estimated_rpm=float(row.get("estimated_rpm") or 0),
    )


# When --fetch is on, build one row's signals by LOOKING UP the SERP facts live,
# while still taking the page-about-you facts from the CSV (defaults if absent).
def _enrich_row(row: dict, serp, authority) -> QuerySignals:
    iy = row.get("is_ymyl")
    it = row.get("intent")
    return signals_from_serp(
        row["query"].strip(),
        serp=serp,
        authority=authority,
        content_uniqueness=float(row.get("content_uniqueness") or 0.5),
        has_named_author=_to_bool(row.get("has_named_author", "false")),
        has_proprietary_data=_to_bool(row.get("has_proprietary_data", "false")),
        domain_age_months=int(row.get("domain_age_months") or 0),
        is_ymyl=_to_bool(iy) if iy not in (None, "") else None,  # blank -> let serp.py guess
        intent=(it.strip().lower() if it else None),
    )


# Open the CSV file, read every row, and grade each one. Returns a list of results.
# If `serp` is given, the SERP-derived signals are fetched live instead of read from the CSV.
def run(path, serp=None, authority=None) -> list[ScoreResult]:
    # `with open(...) as fh:` safely opens the file and auto-closes it when done.
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)  # reads each row as a dictionary keyed by the column headers
        rows = [r for r in reader if (r.get("query") or "").strip()]  # skip blank rows
    if serp is None:
        # Original behavior: every signal comes straight from the CSV.
        return [score_query(row_to_signals(r)) for r in rows]
    # Live-fetch behavior: SERP facts are looked up; page facts still come from the CSV.
    return [score_query(_enrich_row(r, serp, authority)) for r in rows]


# Build the pretty text table that gets printed to the screen.
def format_table(results) -> str:
    lines = [f"{'VERDICT':<12} {'SCORE':>6}  QUERY", "-" * 60]  # header row + a divider line
    # Sort so red lights come first, and within each group, lowest score first.
    ordered = sorted(results, key=lambda r: (_VERDICT_ORDER[r.verdict.value], -r.score))
    for r in ordered:
        # The `:<12`, `:>6.1f` parts are spacing rules so the columns line up neatly.
        lines.append(f"{r.verdict.value:<12} {r.score:>6.1f}  {r.query}")
    return "\n".join(lines)  # glue all the lines together with line breaks


# `main` is what runs when you launch the tool from the terminal.
def main(argv=None) -> list[ScoreResult]:
    # Set up the command-line options (the file path, and an optional --verbose flag).
    parser = argparse.ArgumentParser(
        prog="index-survival-gate",
        description="Score programmatic-SEO queries by index-survival likelihood before you build them.",
    )
    parser.add_argument("csv_path", help="CSV of query signals (see examples/queries.csv)")
    parser.add_argument(
        "--verbose", "-v", action="store_true",  # a simple on/off switch
        help="print the single highest-leverage factor per query",
    )
    parser.add_argument(
        "--fetch", action="store_true",
        help="auto-fill the SERP signals (AI Overview, incumbent strength) from a live Google "
             "search; needs SERPER_API_KEY or SERPAPI_KEY (and optionally OPENPAGERANK_API_KEY)",
    )
    args = parser.parse_args(argv)  # read whatever the user typed

    # If --fetch is requested, wire up live providers from environment variables.
    serp = authority = None
    if args.fetch:
        serp = serp_provider_from_env()
        if serp is None:
            parser.error("--fetch needs a SERP API key: set SERPER_API_KEY or SERPAPI_KEY")
        authority = authority_provider_from_env()

    results = run(args.csv_path, serp=serp, authority=authority)  # grade the file
    print(format_table(results))  # show the table
    # If the user asked for --verbose, also print the #1 reason for each page idea.
    if args.verbose:
        print()
        for r in results:
            top = r.reasons[0] if r.reasons else "—"  # the biggest reason, or a dash if none
            print(f"• {r.query}: {top}")
    return results


# This line means: only run main() when this file is executed directly,
# not when it's imported by another file. A common Python pattern.
if __name__ == "__main__":
    main()
