-- Reporting views over the IPV results store (SQLite, window functions).

-- Run-over-run comparison per instrument: prior deviation and level via LAG.
CREATE VIEW IF NOT EXISTS v_ipv_history AS
WITH r AS (
    SELECT
        as_of,
        instrument_id,
        asset_class,
        desk_mark,
        consensus,
        deviation_bps,
        dispersion_bps,
        fresh_sources,
        level,
        breach,
        ipv_adjustment_usd,
        closeout_adjustment_usd,
        LAG(deviation_bps) OVER (PARTITION BY instrument_id ORDER BY as_of) AS prev_deviation_bps,
        LAG(level)         OVER (PARTITION BY instrument_id ORDER BY as_of) AS prev_level
    FROM ipv_results
)
SELECT * FROM r;

-- Findings ranked most severe first within each run.
CREATE VIEW IF NOT EXISTS v_findings_ranked AS
SELECT
    f.*,
    RANK() OVER (PARTITION BY as_of ORDER BY severity DESC, finding_id) AS severity_rank
FROM findings f;

-- Total fair value adjustment by asset class with a running total across runs.
CREATE VIEW IF NOT EXISTS v_adjustment_summary AS
WITH by_class AS (
    SELECT
        as_of,
        asset_class,
        SUM(ipv_adjustment_usd)      AS ipv_adjustment_usd,
        SUM(closeout_adjustment_usd) AS closeout_adjustment_usd,
        SUM(ipv_adjustment_usd + closeout_adjustment_usd) AS total_adjustment_usd
    FROM ipv_results
    GROUP BY as_of, asset_class
)
SELECT
    b.*,
    SUM(b.total_adjustment_usd) OVER (
        PARTITION BY b.asset_class ORDER BY b.as_of
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS running_total_usd
FROM by_class b;
