# index-survival-gate

**Before you point 11 AI agents at 1,000 "boring tools" pages, score whether Google will actually index them.**

This is the gate the viral "build a $10K/mo passive tool site with AI agents" playbooks skip. It takes your target queries + a few signals about each candidate page and returns a verdict — `BUILD`, `FUNNEL_ONLY`, or `DON'T_BUILD` — *before* you spend the build.

## Why this exists

I ran best-in-class technical SEO on a real, content-heavy site — server-side rendering, JSON-LD, a clean sitemap, the Google Indexing API on a cron, aggressive CDN caching — and still stalled at ~2 branded impressions a day. The pages got **crawled and then refused the index**: `Crawled - currently not indexed`. That status is not a crawl bug you can fix with better markup. It's a *content-quality / trust verdict*.

The 2026 playbooks optimize the part that was never the bottleneck (on-page SEO) and ignore the part that actually decides it: does this page earn the index at all? Meanwhile:

- Google's spam policy explicitly names **"scaled content abuse"** — mass AI-generated pages built to rank — and enforces it with algorithmic suppression *and* manual actions.
- **AI Overviews** now answer most calculator/converter/how-to queries in-SERP (~83% zero-click), so even a #1 rank bleeds clicks.
- The categories a new domain *can* rank for have the **lowest** ad RPM; the high-RPM finance/health niches are **YMYL** fortresses gated by E-E-A-T.
- What survived Google's filtering was **rich-dataset / proprietary-data** programs — not template-filled stubs.

So: don't generate the page farm. **Score the queries first, build only what survives.**

## Install

```bash
git clone <your-fork> && cd index-survival-gate
# pure standard library — nothing to install to run it
python -m index_survival_gate examples/queries.csv --verbose
```

## Use it as a library

```python
from index_survival_gate import QuerySignals, Intent, score_query

verdict = score_query(QuerySignals(
    query="covered call annualized yield (live chains)",
    ai_overview_present=False,
    top_incumbent_da=30,
    content_uniqueness=0.90,     # from your own quality gate (e.g. an LLM critic + embedding alignment)
    is_ymyl=True,
    has_named_author=True,
    has_proprietary_data=True,   # live/computed data a template-filler can't replicate
    intent=Intent.TRANSACTIONAL_TOOL,
    domain_age_months=18,
))
print(verdict.verdict, verdict.score, verdict.reasons[0])
# Verdict.BUILD 100.0 'Transactional-tool intent — low impressions/session ...'
```

## Use it as a CLI

```bash
python -m index_survival_gate examples/queries.csv
```

```
VERDICT       SCORE  QUERY
------------------------------------------------------------
DONT_BUILD      0.0  pdf to word converter
DONT_BUILD      5.0  mortgage payment calculator
DONT_BUILD      8.5  unit converter
FUNNEL_ONLY    53.5  best moomoo vs ibkr for singapore options
BUILD         100.0  covered call annualized yield (live chains)
```

Add `--verbose` to print the single highest-leverage factor per query.

## The signals

| signal | meaning |
| --- | --- |
| `ai_overview_present` | Does an AI Overview / onebox answer this query in-SERP? (zero-click risk) |
| `top_incumbent_da` | Strongest competitor's domain authority in the top 5 (link-equity wall) |
| `content_uniqueness` | 0–1; wire this to your own LLM critic + embedding-alignment gate |
| `is_ymyl` | Finance/health/legal — strict E-E-A-T, longer sandbox |
| `has_named_author` | Real-name, credentialed byline |
| `has_proprietary_data` | Live/computed data a clone can't replicate — the strongest moat |
| `intent` | `transactional_tool` / `informational` / `commercial` |
| `domain_age_months` | Age of the domain you'd publish on (sandbox) |

## Auto-fill the signals from a live Google search

Typing the signals by hand is fine for a few queries. For a real build list, let the tool
fetch them. Set an API key and add `--fetch`:

```bash
export SERPER_API_KEY=...        # cheap, 2,500 free credits   (or:)
export SERPAPI_KEY=...           # has true AI-Overview data, 250 free/month
export OPENPAGERANK_API_KEY=...  # optional: free domain-authority scores

python -m index_survival_gate examples/queries.csv --fetch
```

With `--fetch`, these signals are looked up live and override the CSV:

- `ai_overview_present` — from the AI Overview (SerpApi) or the featured snippet (Serper)
- `top_incumbent_da` — the strongest domain authority among the top organic results
- `intent` and `is_ymyl` — guessed from the query words (only when the CSV leaves them blank)

The remaining signals are about **your** page and can't be fetched, so you still supply them
(CSV columns, with sensible defaults): `content_uniqueness`, `has_named_author`,
`has_proprietary_data`, `domain_age_months`.

Domain authority uses **Open PageRank** (free, 0–10 scaled to 0–100) when `OPENPAGERANK_API_KEY`
is set, otherwise a small built-in list of well-known high-authority domains — so it still works
with no key at all.

### From Python

```python
from index_survival_gate import signals_from_serp, SerperProvider, StaticAuthority, score_query

signals = signals_from_serp(
    "covered call annualized yield calculator",
    serp=SerperProvider(),          # reads SERPER_API_KEY from the environment
    authority=StaticAuthority(),    # or OpenPageRankAuthority() with a key
    content_uniqueness=0.9, has_named_author=True, has_proprietary_data=True,
    domain_age_months=18,
)
print(score_query(signals).verdict)
```

Keys are read from environment variables only — never hard-code them in the repo.

## How the verdict is decided

Two **hard gates** short-circuit to `DON'T_BUILD` — the failure modes with receipts behind them:

1. Thin/derivative content on a young domain → the `Crawled - currently not indexed` pattern.
2. A YMYL query with no named author on a young domain → the E-E-A-T wall.

Everything else is a transparent 0–100 score (AI-Overview presence, incumbent strength, transactional intent, content uniqueness, and domain age drag it down; proprietary data and a named author lift it). `≥60 → BUILD`, `35–59 → FUNNEL_ONLY`, `<35 → DON'T_BUILD`. The thresholds and weights live in `scorer.py` — tune them to your own data.

This is intentionally a small, legible heuristic, not a black box. It exists to make you *delete rows from your build list* before you generate a single page.

## Roadmap

- ✅ Auto-populate signals from a live SERP fetch (`--fetch`; Serper.dev / SerpApi + Open PageRank).
- Wire `content_uniqueness` to a real LLM-critic + embedding-alignment scorer.
- Emit a `FUNNEL_ONLY` remediation plan (which 10 tools to build deep vs. the 990 to skip).

## Tests

```bash
python -m unittest discover -s tests -t .
```

## License

MIT.
