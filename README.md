# IPV & Fair Value Toolkit

![tests](https://github.com/Georgian-86/ipv-fair-value-toolkit/actions/workflows/tests.yml/badge.svg)

An Independent Price Verification toolkit in the Product Control mould:
it benchmarks desk marks against multi-source vendor data, forms a
robust consensus, classifies every instrument into the IFRS 13 fair
value hierarchy, computes valuation adjustments, and runs a
YAML-configured check framework built on a citizen-developer model, so
valuations analysts add and tune rules without touching code.

Zero infrastructure: SQLite storage, pure pandas methodology, a
Streamlit review dashboard and a VBA-automated Excel sign-off pack.
Companion project: [trade-pnl-control-platform](https://github.com/Georgian-86/trade-pnl-control-platform)
covers the daily P&L side of the same control stack.

## See it run

![IPV review dashboard](docs/img/dashboard.png)

That is the seeded demo's final run, live in the dashboard: a 1.48m USD
total fair value adjustment, one tolerance breach, seven ranked
findings, and three Level 3 instruments.

## Quickstart

Python 3.9+, nothing else.

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev,app]"

.venv/bin/ipv init-db
.venv/bin/ipv generate --seed 7
.venv/bin/ipv run --as-of 2026-06-30
.venv/bin/ipv run --as-of 2026-07-31
.venv/bin/ipv run --as-of 2026-08-04
.venv/bin/ipv export-pack --as-of 2026-08-04

.venv/bin/streamlit run app/dashboard.py
```

Seeded generator, so the numbers below reproduce byte for byte.

## The demo tells a story

Five stories are planted in the synthetic desk (see
`src/ipv_toolkit/generate_data.py`); the final run catches all of them
and two organic ones, ranked most severe first:

```
1 mark-vs-consensus         HIGH   CORP31       mark 91.8629 vs consensus 90.9962: +95.2 bps
                                                breaches 50 bps; adjustment -285,490.98 USD
2 single-source-marks       HIGH   FINCO28      1 fresh source against a floor of 2; Level 3
3 single-source-marks       HIGH   EXOT_NOTE_A  1 fresh source against a floor of 2; Level 3
4 vendor-dispersion-exotics HIGH   STRUCT_C     dispersion 528 bps exceeds 300 bps
5 level-migrations          MEDIUM BRR29        hierarchy migration Level 1 -> Level 2
6 level-migrations          MEDIUM STRUCT_C     hierarchy migration Level 2 -> Level 3
7 stale-vendor-quotes       MEDIUM FINCO28      VNDR_B quote 15 days old (window 7); excluded
```

Two details worth noticing:

- **The stale feed cascades.** FINCO28's second vendor went quiet in
  July. The toolkit excludes the dead quote (finding 7), which leaves
  one fresh source, which triggers the single-source rule (finding 2)
  and drops the bond to Level 3. One upstream failure, three correct
  consequences, none of them silent.
- **A dispersed market is not a marked-away desk.** STRUCT_C's vendors
  disagree by 528 bps, but the desk mark sits near the median, so there
  is no IPV breach; the dispersion and migration checks carry the story
  instead. Different failure modes, different controls.

## How the methodology works

Per instrument and as-of date: stale vendor quotes are excluded, the
consensus is the **median** of fresh quotes (a deliberate-outlier test
proves one bad print moves it by nothing), dispersion and deviation are
computed in basis points, observability rules classify the IFRS 13
level, and two adjustments follow: an IPV adjustment to consensus when
deviation breaches the asset class tolerance, and a bid-offer close-out
reserve that is a cost for longs and shorts alike. The full derivation
and the planted-story table live in
[docs/METHODOLOGY.md](docs/METHODOLOGY.md).

## The citizen-developer check framework

The centrepiece. Engineers ship small reusable components; analysts
compose actual rules in [config/checks.yml](config/checks.yml):

```yaml
- name: vendor-dispersion-bonds
  type: dispersion_limit        # which component
  severity: 70
  scope: CORP_BOND              # optional asset class filter
  params:
    max_dispersion_bps: 200     # analyst-tuned, no code change
```

Components self-register by type name; loading fails loudly on an
unknown type; every instance runs against the same context and its
findings land severity-ranked in SQL. Adding a brand-new component is
one small subclass ([docs/CHECKS.md](docs/CHECKS.md) shows a complete
example). Code defines capability, configuration defines policy.

## What is inside

| Piece | Where | Notes |
|---|---|---|
| Methodology engine | `src/ipv_toolkit/methodology.py` | pure pandas: consensus, dispersion, deviation, hierarchy, adjustments |
| Check framework | `src/ipv_toolkit/checks/` | registry + YAML instances; five built-in components |
| SQL reporting layer | `sql/views.sql` | LAG for run-over-run history, RANK for findings, SUM OVER for running totals |
| Pipeline + audit | `src/ipv_toolkit/pipeline.py` | `ipv` CLI; every run logged with status and detail |
| Review dashboard | `app/dashboard.py` | Streamlit, read-only over the results store |
| Excel sign-off pack | `export_signoff.py`, `excel/IPVPack.bas` | generated workbook + VBA breach summary, sign-off stamp, PDF export |
| Tests | `tests/` | 22 tests: methodology proofs, framework contracts, full end-to-end on the seeded desk |
| CI | `.github/workflows/tests.yml` | Python 3.9 and 3.12 matrix |

## Design choices worth challenging

**Why median consensus?** Because vendors misprint. The mean moves with
every outlier; the median needs a majority to be wrong.

**Why is a single source not a breach?** One quote cannot corroborate a
mark, only decorate it. The honest output is "unobservable": a Level 3
classification and a single-source finding, not a fake deviation number.

**Why SQLite?** The methodology is the point here, not the
infrastructure; anyone can run this in thirty seconds. SQLAlchemy means
PostgreSQL is a connection-string change, and the SQL layer already
leans on window functions, not on a toy dialect.

**Known limits.** Single currency, float64 with cent rounding,
equal-weighted vendors. Source quality tiers, prudent valuation
percentiles and multi-currency are roadmap, not vapourware in the code.

## Testing

```bash
pytest
```

22 tests in under a second: median robustness against a planted
outlier, breach adjustment arithmetic, staleness exclusion, long/short
close-out symmetry, hierarchy boundaries, YAML loading and scoping
contracts, each built-in component in isolation, and a full end-to-end
run over the seeded desk asserting every planted story lands with the
intended mechanism and no false breaches.
