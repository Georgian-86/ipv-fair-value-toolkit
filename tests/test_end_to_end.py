"""End-to-end over the seeded demo desk in a temp SQLite database:
every planted story must be caught by the intended mechanism, and the
sign-off pack must export.

SQLite needs no infrastructure, so this full-stack test runs everywhere,
including CI, with no markers or services.
"""
import pandas as pd
import pytest

from ipv_toolkit import generate_data
from ipv_toolkit.db import get_engine, read_df
from ipv_toolkit.export_signoff import export_pack
from ipv_toolkit.pipeline import run_as_of

FINAL = "2026-08-04"


@pytest.fixture(scope="module")
def engine(tmp_path_factory, monkeypatch_module=None):
    db = tmp_path_factory.mktemp("db") / "ipv_test.db"
    eng = get_engine(db)
    generate_data.generate(seed=7, engine=eng)
    for as_of in ("2026-06-30", "2026-07-31", FINAL):
        run_as_of(eng, as_of)
    return eng


def findings(engine, check_type, as_of=FINAL):
    return read_df(engine,
                   "SELECT * FROM findings WHERE as_of = :d AND check_type = :t",
                   {"d": as_of, "t": check_type})


def test_all_runs_completed(engine):
    runs = read_df(engine, "SELECT status, COUNT(*) AS n FROM runs GROUP BY status")
    assert dict(zip(runs["status"], runs["n"])) == {"COMPLETED": 3}


def test_s1_marked_away_bond_breaches_and_adjusts(engine):
    row = read_df(engine,
                  "SELECT * FROM ipv_results WHERE as_of = :d "
                  "AND instrument_id = 'CORP31'", {"d": FINAL}).iloc[0]
    assert row["breach"] == 1
    assert row["deviation_bps"] > 50
    assert row["ipv_adjustment_usd"] < 0          # mark above consensus: write-down
    hits = findings(engine, "deviation_vs_consensus")
    assert "CORP31" in set(hits["instrument_id"])


def test_s2_stale_feed_flagged_and_excluded(engine):
    hits = findings(engine, "stale_quote")
    mine = hits[hits["instrument_id"] == "FINCO28"]
    assert len(mine) == 1
    assert "VNDR_B" in mine["detail"].iloc[0]
    row = read_df(engine,
                  "SELECT total_sources, fresh_sources FROM ipv_results "
                  "WHERE as_of = :d AND instrument_id = 'FINCO28'",
                  {"d": FINAL}).iloc[0]
    assert row["total_sources"] == 2 and row["fresh_sources"] == 1


def test_s3_single_source_exotic_is_level_3(engine):
    row = read_df(engine,
                  "SELECT fresh_sources, level FROM ipv_results "
                  "WHERE as_of = :d AND instrument_id = 'EXOT_NOTE_A'",
                  {"d": FINAL}).iloc[0]
    assert row["fresh_sources"] == 1 and row["level"] == 3
    assert "EXOT_NOTE_A" in set(findings(engine, "single_source")["instrument_id"])


def test_s4_dispersion_blowup_flagged(engine):
    row = read_df(engine,
                  "SELECT dispersion_bps FROM ipv_results WHERE as_of = :d "
                  "AND instrument_id = 'STRUCT_C'", {"d": FINAL}).iloc[0]
    assert row["dispersion_bps"] > 300
    assert "STRUCT_C" in set(findings(engine, "dispersion_limit")["instrument_id"])


def test_s5_level_migration_detected(engine):
    prev = read_df(engine,
                   "SELECT level FROM ipv_results WHERE as_of = '2026-07-31' "
                   "AND instrument_id = 'STRUCT_C'").iloc[0]["level"]
    curr = read_df(engine,
                   "SELECT level FROM ipv_results WHERE as_of = :d "
                   "AND instrument_id = 'STRUCT_C'", {"d": FINAL}).iloc[0]["level"]
    assert (prev, curr) == (2, 3)
    hits = findings(engine, "level_migration")
    assert "STRUCT_C" in set(hits["instrument_id"])


def test_sql_views_rank_and_lag(engine):
    ranked = read_df(engine,
                     "SELECT severity, severity_rank FROM v_findings_ranked "
                     "WHERE as_of = :d ORDER BY severity_rank", {"d": FINAL})
    assert len(ranked) >= 4
    assert ranked["severity"].is_monotonic_decreasing
    hist = read_df(engine,
                   "SELECT prev_level, level FROM v_ipv_history "
                   "WHERE as_of = :d AND instrument_id = 'STRUCT_C'",
                   {"d": FINAL}).iloc[0]
    assert (hist["prev_level"], hist["level"]) == (2, 3)


def test_no_false_breaches_on_clean_instruments(engine):
    rows = read_df(engine,
                   "SELECT instrument_id FROM ipv_results "
                   "WHERE as_of = :d AND breach = 1", {"d": FINAL})
    assert set(rows["instrument_id"]) == {"CORP31"}


def test_signoff_pack_exports(engine, tmp_path, monkeypatch):
    monkeypatch.setenv("IPV_OUTPUT_DIR", str(tmp_path))
    path = export_pack(engine, FINAL)
    from openpyxl import load_workbook
    wb = load_workbook(path)
    assert wb.sheetnames == ["Summary", "IPV_Results", "Findings", "Sign_Off"]
