"""Seeded synthetic desk: instruments, positions, desk marks and
multi-vendor quotes across three as-of dates, with five planted stories
for the toolkit to catch:

  S1 marked away    CORP31 desk mark drifts +85 bps from consensus on the
                    final run (bond tolerance is 50 bps)
  S2 stale feed     VNDR_B stops quoting FINCO28 after 2026-07-20
  S3 single source  EXOT_NOTE_A only ever has one quotable source
  S4 dispersion     STRUCT_C's vendors disagree by hundreds of bps on the
                    final run
  S5 migration      S4 pushes STRUCT_C from Level 2 to Level 3

Deterministic under a fixed seed; data lands straight in SQLite.
"""
import argparse
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import text

from .db import get_engine, init_db

AS_OFS = [date(2026, 6, 30), date(2026, 7, 31), date(2026, 8, 4)]

# instrument_id, name, asset_class, base price, vendor sources
INSTRUMENTS = [
    ("AAPL",       "Apple Inc",              "EQUITY",    228.0, ["VNDR_A", "VNDR_B", "VNDR_C", "BRKR_D"]),
    ("MSFT",       "Microsoft Corp",         "EQUITY",    452.0, ["VNDR_A", "VNDR_B", "VNDR_C"]),
    ("NVDA",       "NVIDIA Corp",            "EQUITY",    131.0, ["VNDR_A", "VNDR_B", "VNDR_C", "BRKR_D"]),
    ("SAP",        "SAP SE ADR",             "EQUITY",    208.0, ["VNDR_A", "VNDR_B", "VNDR_C"]),
    ("HSBA",       "HSBC Holdings ADR",      "EQUITY",     44.5, ["VNDR_A", "VNDR_B", "VNDR_C"]),
    ("SHEL",       "Shell ADR",              "EQUITY",     71.2, ["VNDR_A", "VNDR_B", "VNDR_C"]),
    ("ACME27",     "ACME Corp 5.1% 2027",    "CORP_BOND",  98.6, ["VNDR_A", "VNDR_B", "BRKR_D"]),
    ("BRR29",      "BigRetail 6.4% 2029",    "CORP_BOND",  95.1, ["VNDR_A", "VNDR_B", "VNDR_C"]),
    ("CORP31",     "CorpIndus 5.8% 2031",    "CORP_BOND",  92.3, ["VNDR_A", "VNDR_B", "BRKR_D"]),
    ("FINCO28",    "FinCo 7.2% 2028",        "CORP_BOND",  99.4, ["VNDR_A", "VNDR_B"]),
    ("UTIL30",     "UtilityGrid 4.9% 2030",  "CORP_BOND",  96.8, ["VNDR_A", "VNDR_C"]),
    ("EXOT_NOTE_A", "Rate-linked note A",    "EXOTIC",    101.5, ["BRKR_D"]),
    ("ILLQ_CDS_B", "Illiquid CDS basket B",  "EXOTIC",     88.7, ["VNDR_A", "BRKR_D"]),
    ("STRUCT_C",   "Structured basket C",    "EXOTIC",     94.9, ["VNDR_A", "VNDR_B", "BRKR_D"]),
]

# per asset class: daily drift vol and vendor observation noise (bps)
CLASS_NOISE_BPS = {"EQUITY": 8, "CORP_BOND": 20, "EXOTIC": 60}
CLASS_STEP_VOL = {"EQUITY": 0.015, "CORP_BOND": 0.006, "EXOTIC": 0.01}

MARKED_AWAY = ("CORP31", AS_OFS[2], 85)         # S1: +85 bps on final run
STALE_FEED = ("FINCO28", "VNDR_B", date(2026, 7, 20))   # S2
# S4 (drives S5): fixed per-source offsets in bps so the blowup is
# deterministic; the median source stays near true value, so the desk
# mark does NOT breach, only dispersion does.
DISPERSION_BLOWUP = ("STRUCT_C", AS_OFS[2],
                     {"VNDR_A": -600.0, "VNDR_B": 50.0, "BRKR_D": 700.0})


def generate(seed: int = 7, engine=None) -> None:
    rng = np.random.default_rng(seed)
    engine = engine or get_engine()
    init_db(engine)

    inst_rows, pos_rows, mark_rows, quote_rows = [], [], [], []
    for iid, name, klass, base, sources in INSTRUMENTS:
        inst_rows.append({"instrument_id": iid, "name": name,
                          "asset_class": klass})
        qty = int(rng.integers(200, 4000)) * (10 if klass == "EQUITY" else 100)

        true_px = base
        for i, as_of in enumerate(AS_OFS):
            if i:
                gap_days = (as_of - AS_OFS[i - 1]).days
                step = CLASS_STEP_VOL[klass] * np.sqrt(gap_days / 21.0)
                true_px *= float(np.exp(step * rng.standard_normal()))
            true_px = round(true_px, 4)

            pos_rows.append({"as_of": as_of.isoformat(),
                             "instrument_id": iid, "quantity": qty})

            # desk mark: usually a small honest wobble off true value
            mark_bps = rng.normal(0, CLASS_NOISE_BPS[klass] / 2)
            if (iid, as_of) == MARKED_AWAY[:2]:
                mark_bps = MARKED_AWAY[2]                       # S1
            mark_rows.append({"as_of": as_of.isoformat(),
                              "instrument_id": iid,
                              "mark": round(true_px * (1 + mark_bps / 1e4), 4)})

            for src in sources:
                quote_date = as_of - timedelta(days=int(rng.integers(0, 2)))
                if iid == STALE_FEED[0] and src == STALE_FEED[1] \
                        and as_of > STALE_FEED[2]:
                    quote_date = STALE_FEED[2]                  # S2: feed died
                noise_bps = rng.normal(0, CLASS_NOISE_BPS[klass])
                if (iid, as_of) == DISPERSION_BLOWUP[:2]:
                    noise_bps = DISPERSION_BLOWUP[2][src]           # S4
                quote_rows.append({
                    "as_of": as_of.isoformat(),
                    "instrument_id": iid,
                    "source": src,
                    "quote_date": quote_date.isoformat(),
                    "price": round(true_px * (1 + noise_bps / 1e4), 4),
                })

    with engine.begin() as conn:
        for table in ("vendor_prices", "desk_marks", "positions",
                      "instruments"):
            conn.execute(text("DELETE FROM %s" % table))
        conn.execute(text(
            "INSERT INTO instruments (instrument_id, name, asset_class) "
            "VALUES (:instrument_id, :name, :asset_class)"), inst_rows)
        conn.execute(text(
            "INSERT INTO positions (as_of, instrument_id, quantity) "
            "VALUES (:as_of, :instrument_id, :quantity)"), pos_rows)
        conn.execute(text(
            "INSERT INTO desk_marks (as_of, instrument_id, mark) "
            "VALUES (:as_of, :instrument_id, :mark)"), mark_rows)
        conn.execute(text(
            "INSERT INTO vendor_prices (as_of, instrument_id, source, "
            "quote_date, price) VALUES (:as_of, :instrument_id, :source, "
            ":quote_date, :price)"), quote_rows)


def main():
    ap = argparse.ArgumentParser(description="Generate the seeded demo desk")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    generate(args.seed)
    print("seeded desk written for as-of dates: %s"
          % ", ".join(d.isoformat() for d in AS_OFS))


if __name__ == "__main__":
    main()
