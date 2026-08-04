"""SQLite store: schema bootstrap and small helpers.

SQLite keeps the toolkit runnable with zero infrastructure; the SQL layer
still uses window functions (LAG, RANK, SUM OVER) via sql/views.sql, and
SQLAlchemy means a swap to PostgreSQL is a connection-string change.
"""
from pathlib import Path
from typing import Optional

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .config import ROOT, db_path

SCHEMA = """
CREATE TABLE IF NOT EXISTS instruments (
    instrument_id TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    asset_class   TEXT NOT NULL CHECK (asset_class IN ('EQUITY','CORP_BOND','EXOTIC'))
);

CREATE TABLE IF NOT EXISTS positions (
    as_of         TEXT NOT NULL,
    instrument_id TEXT NOT NULL REFERENCES instruments(instrument_id),
    quantity      REAL NOT NULL,
    PRIMARY KEY (as_of, instrument_id)
);

CREATE TABLE IF NOT EXISTS desk_marks (
    as_of         TEXT NOT NULL,
    instrument_id TEXT NOT NULL REFERENCES instruments(instrument_id),
    mark          REAL NOT NULL CHECK (mark > 0),
    PRIMARY KEY (as_of, instrument_id)
);

CREATE TABLE IF NOT EXISTS vendor_prices (
    as_of         TEXT NOT NULL,
    instrument_id TEXT NOT NULL REFERENCES instruments(instrument_id),
    source        TEXT NOT NULL,
    quote_date    TEXT NOT NULL,
    price         REAL NOT NULL CHECK (price > 0),
    PRIMARY KEY (as_of, instrument_id, source)
);

CREATE TABLE IF NOT EXISTS ipv_results (
    as_of                   TEXT NOT NULL,
    instrument_id           TEXT NOT NULL REFERENCES instruments(instrument_id),
    asset_class             TEXT NOT NULL,
    quantity                REAL NOT NULL,
    desk_mark               REAL NOT NULL,
    consensus               REAL,
    total_sources           INTEGER NOT NULL,
    fresh_sources           INTEGER NOT NULL,
    dispersion_bps          REAL,
    deviation_bps           REAL,
    tolerance_bps           REAL NOT NULL,
    breach                  INTEGER NOT NULL,
    level                   INTEGER NOT NULL,
    ipv_adjustment_usd      REAL NOT NULL,
    closeout_adjustment_usd REAL NOT NULL,
    PRIMARY KEY (as_of, instrument_id)
);

CREATE TABLE IF NOT EXISTS findings (
    finding_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    as_of         TEXT NOT NULL,
    check_name    TEXT NOT NULL,
    check_type    TEXT NOT NULL,
    severity      REAL NOT NULL,
    severity_band TEXT NOT NULL,
    instrument_id TEXT,
    detail        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    as_of       TEXT NOT NULL,
    started_at  TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT,
    status      TEXT NOT NULL DEFAULT 'RUNNING',
    detail      TEXT NOT NULL DEFAULT '{}'
);
"""


def get_engine(path: Optional[Path] = None) -> Engine:
    p = Path(path) if path else db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    return create_engine("sqlite:///%s" % p, future=True)


def init_db(engine: Engine) -> None:
    with engine.begin() as conn:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(text(stmt))
        views = (ROOT / "sql" / "views.sql").read_text()
        for stmt in views.split(";"):
            body = "\n".join(ln for ln in stmt.splitlines()
                             if not ln.strip().startswith("--"))
            if body.strip():
                conn.execute(text(body))


def read_df(engine: Engine, sql: str, params: Optional[dict] = None) -> pd.DataFrame:
    with engine.connect() as conn:
        return pd.read_sql_query(text(sql), conn, params=params or {})
