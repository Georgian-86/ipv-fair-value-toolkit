"""The IPV methodology. Pure pandas, no database access.

For each instrument at an as-of date:

  1. Vendor quotes older than the asset class staleness window are
     excluded; what survives are the "fresh" sources.
  2. Consensus = median of fresh vendor prices (median so one bad print
     cannot drag the benchmark; the deliberate-outlier test proves it).
  3. Dispersion = stdev of fresh prices over consensus, in basis points.
     It measures how much the market agrees with itself.
  4. Deviation = (desk mark - consensus) / consensus, in basis points.
     It measures how far the trader is from the market.
  5. IFRS 13 hierarchy: observability rules from config classify each
     instrument Level 1/2/3 on fresh-source count and dispersion.
  6. Adjustments:
     - IPV adjustment: if |deviation| breaches the asset class tolerance,
       the mark is adjusted to consensus: (consensus - mark) * quantity.
     - Bid-offer close-out: a reserve for the cost of exiting the
       position, -|quantity| * mark * half_spread_bps / 10^4. Always a
       cost, long or short.

Everything configurable lives in config/ipv.yml.
"""
from datetime import date, datetime
from typing import Optional

import numpy as np
import pandas as pd

BPS = 10_000.0


def _to_date(x) -> date:
    if isinstance(x, date) and not isinstance(x, datetime):
        return x
    if isinstance(x, datetime):
        return x.date()
    return datetime.strptime(str(x)[:10], "%Y-%m-%d").date()


def run_ipv(as_of, instruments: pd.DataFrame, positions: pd.DataFrame,
            desk_marks: pd.DataFrame, vendor_prices: pd.DataFrame,
            cfg: dict) -> pd.DataFrame:
    """Full IPV pass for one as-of date.

    instruments   : instrument_id, asset_class
    positions     : instrument_id, quantity
    desk_marks    : instrument_id, mark
    vendor_prices : instrument_id, source, quote_date, price
    Returns one row per instrument with consensus, deviation, hierarchy
    level and both adjustments.
    """
    as_of = _to_date(as_of)
    stale_cfg = cfg["staleness"]["max_age_days"]
    tol_cfg = cfg["tolerance_bps"]
    spread_cfg = cfg["half_spread_bps"]
    hier = cfg["hierarchy"]
    min_sources = cfg["consensus"]["min_sources"]

    base = (instruments.merge(desk_marks, on="instrument_id")
                       .merge(positions, on="instrument_id", how="left"))
    base["quantity"] = base["quantity"].fillna(0.0)

    vp = vendor_prices.copy()
    vp["age_days"] = vp["quote_date"].map(lambda q: (as_of - _to_date(q)).days)

    rows = []
    for row in base.itertuples(index=False):
        iid, klass = row.instrument_id, row.asset_class
        mark, qty = float(row.mark), float(row.quantity)
        quotes = vp[vp["instrument_id"] == iid]
        fresh = quotes[quotes["age_days"] <= stale_cfg[klass]]

        total_n, fresh_n = int(len(quotes)), int(len(fresh))
        consensus = dispersion_bps = deviation_bps = None
        if fresh_n >= min_sources:
            prices = fresh["price"].astype(float)
            consensus = float(np.median(prices))
            dispersion_bps = float(prices.std(ddof=0) / consensus * BPS)
            deviation_bps = float((mark - consensus) / consensus * BPS)
        elif fresh_n == 1:
            # a single source cannot form a consensus, but the quote is
            # still recorded as the only observable input
            consensus = float(fresh["price"].iloc[0])
            dispersion_bps = None
            deviation_bps = float((mark - consensus) / consensus * BPS)

        level = classify_level(fresh_n, dispersion_bps, hier)

        tolerance = float(tol_cfg[klass])
        breach = (deviation_bps is not None and fresh_n >= min_sources
                  and abs(deviation_bps) > tolerance)
        ipv_adj = (consensus - mark) * qty if breach else 0.0
        closeout = -abs(qty) * mark * float(spread_cfg[klass]) / BPS

        rows.append({
            "instrument_id": iid,
            "asset_class": klass,
            "quantity": qty,
            "desk_mark": mark,
            "consensus": None if consensus is None else round(consensus, 6),
            "total_sources": total_n,
            "fresh_sources": fresh_n,
            "dispersion_bps": None if dispersion_bps is None else round(dispersion_bps, 2),
            "deviation_bps": None if deviation_bps is None else round(deviation_bps, 2),
            "tolerance_bps": tolerance,
            "breach": int(breach),
            "level": level,
            "ipv_adjustment_usd": round(ipv_adj, 2),
            "closeout_adjustment_usd": round(closeout, 2),
        })
    return pd.DataFrame(rows)


def classify_level(fresh_sources: int, dispersion_bps: Optional[float],
                   hier: dict) -> int:
    """IFRS 13 hierarchy from input observability; first rule that
    matches wins, anything unmatched is Level 3."""
    for level, key in ((1, "level_1"), (2, "level_2")):
        rule = hier[key]
        if fresh_sources < rule["min_fresh_sources"]:
            continue
        if dispersion_bps is None:
            continue
        if dispersion_bps <= rule["max_dispersion_bps"]:
            return level
    return 3
