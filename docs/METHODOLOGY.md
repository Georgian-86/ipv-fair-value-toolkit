# IPV methodology

## Why IPV exists

Traders mark their own books. Independent Price Verification is the
periodic control that re-derives those marks from sources the desk does
not control, quantifies the gap, and adjusts the books where the gap
breaches tolerance. It is a core Product Control activity: the desk owns
the P&L, valuations owns the truth of it.

## The pipeline per instrument

1. **Freshness filter.** Vendor quotes older than the asset class
   staleness window (config: `staleness.max_age_days`) are excluded.
   A stale feed must not vote on today's fair value, and its exclusion
   is itself surfaced by the `stale_quote` check.

2. **Consensus.** The median of fresh vendor prices. Median, not mean,
   because one wrong vendor print must not drag the benchmark; the test
   suite proves a 150 percent outlier moves the consensus by nothing.
   Below `consensus.min_sources` fresh quotes no consensus is formed.

3. **Dispersion.** Population standard deviation of fresh quotes over
   consensus, in basis points. It measures how much the market agrees
   with itself, and feeds both the hierarchy classification and the
   `dispersion_limit` check.

4. **Deviation.** `(desk_mark - consensus) / consensus` in basis points:
   how far the trader is from the market.

5. **Hierarchy (IFRS 13).** Observability rules classify each
   instrument:

   | Level | Meaning | Rule (config: `hierarchy`) |
   |---|---|---|
   | 1 | quoted prices in active markets | at least 3 fresh sources, dispersion at most 25 bps |
   | 2 | observable inputs | at least 2 fresh sources, dispersion at most 150 bps |
   | 3 | unobservable inputs | everything else |

   Rules are evaluated top-down, first match wins. A migration between
   levels is a disclosure event, so the `level_migration` check reports
   any change against the prior run.

6. **Adjustments.**

   - **IPV adjustment**: when `|deviation|` breaches the asset class
     tolerance (config: `tolerance_bps`), the book is adjusted to
     consensus: `(consensus - mark) * quantity`. A mark above consensus
     on a long produces a negative number, a write-down.
   - **Bid-offer close-out**: exiting a position crosses the spread, so
     carrying it at mid overstates value. The reserve is
     `-|quantity| * mark * half_spread_bps / 10^4`, a cost for longs and
     shorts alike (proved in tests).

## What the planted demo stories exercise

| Story | Instrument | Mechanism that catches it |
|---|---|---|
| S1 marked away +85 bps | CORP31 | deviation breach, write-down adjustment |
| S2 vendor feed dies | FINCO28 | stale_quote finding; consensus re-formed from the survivor |
| S3 one source only | EXOT_NOTE_A | single_source finding, Level 3 |
| S4 vendors disagree wildly | STRUCT_C | dispersion_limit finding |
| S5 consequence of S4 | STRUCT_C | level_migration finding, Level 2 to 3 |

## Honest limits

Single currency (USD) throughout; the multi-currency treatment lives in
the companion trade-pnl-control-platform project. Prices are float64
with cent-level rounding at the edges. Consensus weighting (by source
quality tiers) and prudent valuation percentiles are the natural next
steps and are listed on the roadmap rather than half-built.
