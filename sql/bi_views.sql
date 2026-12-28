-- =============================================================================
-- Enterprise Risk, Stress Testing & KRI Monitoring Pipeline
-- Portable BI Semantic Layer Views (PostgreSQL 16 & SQLite 3 compatible)
-- =============================================================================

DROP VIEW IF EXISTS vw_fact_exposures;
CREATE VIEW vw_fact_exposures AS
SELECT
    reporting_date,
    exposure_id,
    obligor_id,
    segment,
    sector,
    region,
    internal_rating,
    ead,
    pd,
    lgd,
    expected_loss,
    days_past_due,
    ifrs9_stage,
    collateral_value,
    ltv_ratio,
    interest_rate,
    is_default,
    CASE
        WHEN ead > 0 THEN ROUND(CAST(100.0 * collateral_value / ead AS NUMERIC), 4)
        ELSE 0.0
    END AS collateral_coverage_pct,
    CASE WHEN internal_rating IN ('B', 'CCC', 'D') THEN 1 ELSE 0 END AS is_high_risk,
    CASE WHEN ifrs9_stage = 2 THEN 1 ELSE 0 END AS is_stage2,
    CASE WHEN ifrs9_stage = 3 THEN 1 ELSE 0 END AS is_stage3
FROM portfolio_exposures;

DROP VIEW IF EXISTS vw_dim_obligor;
CREATE VIEW vw_dim_obligor AS
WITH latest_period AS (
    SELECT MAX(reporting_date) AS max_date
    FROM portfolio_exposures
)
SELECT
    p.obligor_id,
    MIN(p.segment) AS segment,
    MIN(p.sector) AS sector,
    MIN(p.region) AS region,
    COUNT(*) AS exposure_count,
    ROUND(CAST(SUM(p.ead) AS NUMERIC), 2) AS total_ead
FROM portfolio_exposures p
JOIN latest_period lp ON p.reporting_date = lp.max_date
GROUP BY p.obligor_id;

DROP VIEW IF EXISTS vw_kri_scorecard;
CREATE VIEW vw_kri_scorecard AS
SELECT
    kri_record_id,
    reporting_date,
    kri_code,
    kri_name,
    unit,
    ROUND(CAST(kri_value AS NUMERIC), 4) AS kri_value,
    green_threshold,
    amber_threshold,
    red_threshold,
    direction,
    alert_status,
    ROUND(
        CAST(LAG(kri_value) OVER (PARTITION BY kri_code ORDER BY reporting_date ASC) AS NUMERIC),
        4
    ) AS prev_kri_value,
    ROUND(
        CAST(
            kri_value - LAG(kri_value) OVER (PARTITION BY kri_code ORDER BY reporting_date ASC)
            AS NUMERIC
        ),
        4
    ) AS qoq_change,
    CASE WHEN alert_status IN ('RED', 'AMBER') THEN 1 ELSE 0 END AS is_breach
FROM kri_history;

DROP VIEW IF EXISTS vw_stress_summary;
CREATE VIEW vw_stress_summary AS
WITH baseline_ref AS (
    SELECT
        reporting_date,
        segment,
        expected_loss AS base_expected_loss
    FROM stress_test_results
    WHERE scenario_name = 'Baseline'
)
SELECT
    s.result_id,
    s.run_id,
    s.reporting_date,
    s.scenario_name,
    s.segment,
    ROUND(CAST(s.total_ead AS NUMERIC), 2) AS total_ead,
    ROUND(CAST(s.stressed_pd_avg AS NUMERIC), 6) AS stressed_pd_avg,
    ROUND(CAST(s.stressed_lgd_avg AS NUMERIC), 6) AS stressed_lgd_avg,
    ROUND(CAST(s.expected_loss AS NUMERIC), 2) AS expected_loss,
    ROUND(CAST(s.unexpected_loss AS NUMERIC), 2) AS unexpected_loss,
    ROUND(CAST(s.el_rate AS NUMERIC), 4) AS el_rate,
    ROUND(CAST(s.capital_impact_ratio AS NUMERIC), 4) AS capital_impact_ratio,
    ROUND(
        CAST(s.expected_loss - COALESCE(b.base_expected_loss, 0.0) AS NUMERIC),
        2
    ) AS incremental_el_vs_baseline
FROM stress_test_results s
LEFT JOIN baseline_ref b
    ON s.reporting_date = b.reporting_date AND s.segment = b.segment;
