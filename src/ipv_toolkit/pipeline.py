"""Orchestrator CLI.

    ipv init-db
    ipv generate --seed 7
    ipv run --as-of 2026-08-04
    ipv export-pack --as-of 2026-08-04

Each run: load inputs -> IPV methodology -> persist results -> run the
YAML-configured checks -> persist findings -> audit row in runs.
"""
import argparse
import json
import sys
from datetime import datetime

import pandas as pd
from sqlalchemy import text

from . import generate_data
from .checks import CheckContext, load_checks, run_checks
from .config import checks_config, ipv_config, severity_band
from .db import get_engine, init_db, read_df
from .methodology import run_ipv


def _prior_as_of(engine, as_of: str):
    df = read_df(engine,
                 "SELECT MAX(as_of) AS d FROM ipv_results WHERE as_of < :d",
                 {"d": as_of})
    val = df["d"].iloc[0]
    return None if pd.isna(val) else str(val)


def run_as_of(engine, as_of: str) -> dict:
    with engine.begin() as conn:
        run_id = conn.execute(text(
            "INSERT INTO runs (as_of) VALUES (:d) RETURNING run_id"),
            {"d": as_of}).scalar_one()
    try:
        instruments = read_df(engine,
                              "SELECT instrument_id, asset_class FROM instruments")
        positions = read_df(engine,
                            "SELECT instrument_id, quantity FROM positions "
                            "WHERE as_of = :d", {"d": as_of})
        marks = read_df(engine,
                        "SELECT instrument_id, mark FROM desk_marks "
                        "WHERE as_of = :d", {"d": as_of})
        vendors = read_df(engine,
                          "SELECT instrument_id, source, quote_date, price "
                          "FROM vendor_prices WHERE as_of = :d", {"d": as_of})
        if marks.empty:
            raise ValueError("no desk marks for %s" % as_of)

        cfg = ipv_config()
        results = run_ipv(as_of, instruments, positions, marks, vendors, cfg)

        prior = _prior_as_of(engine, as_of)
        prior_results = None
        if prior:
            prior_results = read_df(engine,
                                    "SELECT instrument_id, level FROM ipv_results "
                                    "WHERE as_of = :d", {"d": prior})

        # age the vendor quotes once, so checks see the same view
        vend = vendors.copy()
        as_of_d = datetime.strptime(as_of, "%Y-%m-%d").date()
        vend["age_days"] = vend["quote_date"].map(
            lambda q: (as_of_d - datetime.strptime(str(q)[:10], "%Y-%m-%d").date()).days)

        ccfg = checks_config()
        checks = load_checks(ccfg)
        ctx = CheckContext(as_of, results, vend, cfg, prior_results)
        findings = run_checks(checks, ctx)

        with engine.begin() as conn:
            conn.execute(text("DELETE FROM ipv_results WHERE as_of = :d"),
                         {"d": as_of})
            conn.execute(text(
                "INSERT INTO ipv_results (as_of, instrument_id, asset_class, "
                " quantity, desk_mark, consensus, total_sources, fresh_sources, "
                " dispersion_bps, deviation_bps, tolerance_bps, breach, level, "
                " ipv_adjustment_usd, closeout_adjustment_usd) "
                "VALUES (:as_of, :instrument_id, :asset_class, :quantity, "
                " :desk_mark, :consensus, :total_sources, :fresh_sources, "
                " :dispersion_bps, :deviation_bps, :tolerance_bps, :breach, "
                " :level, :ipv_adjustment_usd, :closeout_adjustment_usd)"),
                results.assign(as_of=as_of).to_dict("records"))
            conn.execute(text("DELETE FROM findings WHERE as_of = :d"),
                         {"d": as_of})
            for f in findings:
                conn.execute(text(
                    "INSERT INTO findings (as_of, check_name, check_type, "
                    " severity, severity_band, instrument_id, detail) "
                    "VALUES (:as_of, :check_name, :check_type, :severity, "
                    " :band, :instrument_id, :detail)"),
                    {"as_of": as_of, "band": severity_band(f["severity"], ccfg),
                     **f})

        detail = {
            "instruments": int(len(results)),
            "breaches": int(results["breach"].sum()),
            "findings": len(findings),
            "total_adjustment_usd": round(float(
                results["ipv_adjustment_usd"].sum()
                + results["closeout_adjustment_usd"].sum()), 2),
            "levels": {str(k): int(v) for k, v in
                       results["level"].value_counts().sort_index().items()},
        }
        with engine.begin() as conn:
            conn.execute(text(
                "UPDATE runs SET finished_at = datetime('now'), "
                "status = 'COMPLETED', detail = :j WHERE run_id = :r"),
                {"j": json.dumps(detail), "r": run_id})
        return detail
    except Exception as err:
        with engine.begin() as conn:
            conn.execute(text(
                "UPDATE runs SET finished_at = datetime('now'), "
                "status = 'FAILED', detail = :j WHERE run_id = :r"),
                {"j": json.dumps({"error": str(err)}), "r": run_id})
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ipv",
                                 description="IPV & fair value toolkit")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db")
    g = sub.add_parser("generate")
    g.add_argument("--seed", type=int, default=7)
    r = sub.add_parser("run")
    r.add_argument("--as-of", required=True)
    e = sub.add_parser("export-pack")
    e.add_argument("--as-of", required=True)

    args = ap.parse_args(argv)
    engine = get_engine()
    if args.cmd == "init-db":
        init_db(engine)
        print("schema and views ready")
    elif args.cmd == "generate":
        generate_data.generate(args.seed, engine)
        print("seeded desk generated")
    elif args.cmd == "run":
        print(json.dumps(run_as_of(engine, args.as_of), indent=2))
    elif args.cmd == "export-pack":
        from .export_signoff import export_pack
        print("sign-off pack written to %s" % export_pack(engine, args.as_of))
    return 0


if __name__ == "__main__":
    sys.exit(main())
