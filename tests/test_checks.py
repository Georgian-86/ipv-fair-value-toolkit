"""The citizen-developer framework: YAML loading, scoping, unknown types,
and each built-in component against a crafted context."""
import pandas as pd
import pytest

from ipv_toolkit.checks import (CheckContext, UnknownCheckType, load_checks,
                                run_checks)

IPV_CFG = {
    "staleness": {"max_age_days": {"EQUITY": 3, "CORP_BOND": 7}},
}


def results_frame(rows):
    cols = ["instrument_id", "asset_class", "desk_mark", "consensus",
            "fresh_sources", "dispersion_bps", "deviation_bps",
            "tolerance_bps", "breach", "level", "ipv_adjustment_usd"]
    return pd.DataFrame(rows, columns=cols)


BASE_ROW = ["AAA", "EQUITY", 100.0, 100.0, 3, 10.0, 0.0, 25.0, 0, 1, 0.0]


def ctx_with(results, vendors=None, prior=None):
    if vendors is None:
        vendors = pd.DataFrame(columns=["instrument_id", "source",
                                        "quote_date", "price", "age_days"])
    return CheckContext("2026-08-04", results, vendors, IPV_CFG, prior)


def test_unknown_check_type_fails_loudly():
    with pytest.raises(UnknownCheckType):
        load_checks({"checks": [{"name": "x", "type": "nope", "severity": 1}]})


def test_yaml_instances_and_scoping():
    cfg = {"checks": [
        {"name": "eq-only", "type": "dispersion_limit", "severity": 70,
         "scope": "EQUITY", "params": {"max_dispersion_bps": 50}},
    ]}
    checks = load_checks(cfg)
    rows = [
        ["EQ1", "EQUITY", 100, 100, 3, 80.0, 0, 25, 0, 2, 0],     # breach, in scope
        ["BD1", "CORP_BOND", 100, 100, 3, 500.0, 0, 50, 0, 2, 0], # out of scope
    ]
    findings = run_checks(checks, ctx_with(results_frame(rows)))
    assert len(findings) == 1
    assert findings[0]["instrument_id"] == "EQ1"
    assert findings[0]["check_name"] == "eq-only"


def test_stale_quote_component():
    checks = load_checks({"checks": [
        {"name": "stale", "type": "stale_quote", "severity": 60}]})
    vendors = pd.DataFrame([
        {"instrument_id": "AAA", "source": "V1", "quote_date": "2026-08-04",
         "price": 100.0, "age_days": 0},
        {"instrument_id": "AAA", "source": "V2", "quote_date": "2026-07-20",
         "price": 99.0, "age_days": 15},
    ])
    findings = run_checks(checks, ctx_with(results_frame([BASE_ROW]), vendors))
    assert len(findings) == 1
    assert "V2" in findings[0]["detail"]


def test_deviation_component_reports_only_breaches():
    checks = load_checks({"checks": [
        {"name": "dev", "type": "deviation_vs_consensus", "severity": 85}]})
    rows = [
        ["OK1", "EQUITY", 100.0, 100.0, 3, 5.0, 4.0, 25.0, 0, 1, 0.0],
        ["BAD", "EQUITY", 101.0, 100.0, 3, 5.0, 100.0, 25.0, 1, 1, -500.0],
    ]
    findings = run_checks(checks, ctx_with(results_frame(rows)))
    assert [f["instrument_id"] for f in findings] == ["BAD"]


def test_single_source_component():
    checks = load_checks({"checks": [
        {"name": "ss", "type": "single_source", "severity": 80,
         "params": {"min_sources": 2}}]})
    rows = [["ONE", "EQUITY", 100, 100, 1, None, 0, 25, 0, 3, 0]]
    findings = run_checks(checks, ctx_with(results_frame(rows)))
    assert len(findings) == 1
    assert "Level 3" in findings[0]["detail"]


def test_level_migration_component():
    checks = load_checks({"checks": [
        {"name": "mig", "type": "level_migration", "severity": 65}]})
    prior = pd.DataFrame([{"instrument_id": "AAA", "level": 2}])
    rows = [["AAA", "EQUITY", 100, 100, 1, None, 0, 25, 0, 3, 0]]
    findings = run_checks(checks, ctx_with(results_frame(rows), prior=prior))
    assert len(findings) == 1
    assert "Level 2 -> Level 3" in findings[0]["detail"]
    # and silence when there is no prior run
    assert run_checks(checks, ctx_with(results_frame(rows))) == []
