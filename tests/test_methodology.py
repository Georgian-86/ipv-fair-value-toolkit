"""Unit proofs of the IPV methodology: consensus robustness, deviation
math, breach adjustments and hierarchy classification."""
import pandas as pd
import pytest

from ipv_toolkit.methodology import classify_level, run_ipv

CFG = {
    "consensus": {"method": "median", "min_sources": 2},
    "staleness": {"max_age_days": {"EQUITY": 3, "CORP_BOND": 7, "EXOTIC": 15}},
    "tolerance_bps": {"EQUITY": 25, "CORP_BOND": 50, "EXOTIC": 150},
    "hierarchy": {
        "level_1": {"min_fresh_sources": 3, "max_dispersion_bps": 25},
        "level_2": {"min_fresh_sources": 2, "max_dispersion_bps": 150},
    },
    "half_spread_bps": {"EQUITY": 5, "CORP_BOND": 35, "EXOTIC": 120},
}

AS_OF = "2026-08-04"


def frames(klass, mark, qty, quotes):
    instruments = pd.DataFrame([{"instrument_id": "X", "asset_class": klass}])
    positions = pd.DataFrame([{"instrument_id": "X", "quantity": qty}])
    marks = pd.DataFrame([{"instrument_id": "X", "mark": mark}])
    vendors = pd.DataFrame([
        {"instrument_id": "X", "source": "S%d" % i,
         "quote_date": qd, "price": px}
        for i, (qd, px) in enumerate(quotes)])
    return instruments, positions, marks, vendors


def one(instruments, positions, marks, vendors):
    out = run_ipv(AS_OF, instruments, positions, marks, vendors, CFG)
    assert len(out) == 1
    return out.iloc[0]


def test_median_consensus_shrugs_off_one_bad_print():
    r = one(*frames("EQUITY", 100.0, 100, [
        (AS_OF, 100.1), (AS_OF, 99.9), (AS_OF, 100.0), (AS_OF, 250.0)]))
    assert r.consensus == pytest.approx(100.05)   # outlier cannot drag median
    assert abs(r.deviation_bps) < CFG["tolerance_bps"]["EQUITY"]
    assert r.breach == 0


def test_deviation_and_breach_adjustment():
    # mark 1% (100 bps) above consensus on a bond: tolerance 50 bps
    r = one(*frames("CORP_BOND", 101.0, 1000, [
        (AS_OF, 100.0), (AS_OF, 100.0), (AS_OF, 100.0)]))
    assert r.deviation_bps == pytest.approx(100.0, abs=0.01)
    assert r.breach == 1
    assert r.ipv_adjustment_usd == pytest.approx((100.0 - 101.0) * 1000)


def test_within_tolerance_no_adjustment():
    r = one(*frames("CORP_BOND", 100.03, 1000, [
        (AS_OF, 100.0), (AS_OF, 100.0)]))
    assert r.breach == 0
    assert r.ipv_adjustment_usd == 0.0


def test_stale_quotes_are_excluded():
    r = one(*frames("EQUITY", 100.0, 10, [
        (AS_OF, 100.0), (AS_OF, 100.2), ("2026-07-01", 90.0)]))
    assert r.total_sources == 3
    assert r.fresh_sources == 2          # July quote fell outside 3 days
    assert r.consensus == pytest.approx(100.1)


def test_closeout_reserve_is_a_cost_for_long_and_short():
    long_r = one(*frames("EXOTIC", 100.0, 500, [(AS_OF, 100.0), (AS_OF, 100.0)]))
    short_r = one(*frames("EXOTIC", 100.0, -500, [(AS_OF, 100.0), (AS_OF, 100.0)]))
    expected = -500 * 100.0 * 120 / 10_000
    assert long_r.closeout_adjustment_usd == pytest.approx(expected)
    assert short_r.closeout_adjustment_usd == pytest.approx(expected)


def test_single_source_forms_no_consensus_median_but_still_reports():
    r = one(*frames("EXOTIC", 101.5, 100, [(AS_OF, 100.0)]))
    assert r.fresh_sources == 1
    assert r.level == 3
    assert r.breach == 0                 # no consensus, no breach call


def test_hierarchy_rules():
    hier = CFG["hierarchy"]
    assert classify_level(4, 10.0, hier) == 1
    assert classify_level(3, 25.0, hier) == 1     # boundary inclusive
    assert classify_level(3, 60.0, hier) == 2     # too dispersed for L1
    assert classify_level(2, 10.0, hier) == 2     # too few sources for L1
    assert classify_level(2, 400.0, hier) == 3    # dispersion beyond L2
    assert classify_level(1, None, hier) == 3
    assert classify_level(0, None, hier) == 3
