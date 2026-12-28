-- =============================================================================
-- Enterprise Risk, Stress Testing & KRI Monitoring Pipeline
-- Portable ANSI SQL Analytical & KRI Queries (PostgreSQL & SQLite compatible)
-- =============================================================================

-- name: quarterly_portfolio_kris
WITH period_totals AS (
    SELECT
        reporting_date,
        COUNT(*) AS exposure_count,
        SUM(ead) AS total_ead,
        100.0 * SUM(CASE WHEN is_default = 1 THEN ead ELSE 0.0 END) / SUM(ead) AS npl_ratio_pct,
        100.0 * SUM(expected_loss) / SUM(ead) AS el_rate_pct,
        100.0 * SUM(CASE WHEN ifrs9_stage = 2 THEN ead ELSE 0.0 END) / SUM(ead) AS stage2_share_pct,
        100.0 * SUM(
            CASE WHEN internal_rating IN ('B', 'CCC', 'D') THEN ead ELSE 0.0 END
        ) / SUM(ead) AS high_risk_share_pct,
        100.0 * SUM(collateral_value) / SUM(ead) AS collateral_coverage_pct
    FROM portfolio_exposures
    GROUP BY reporting_date
),
obligor_totals AS (
    SELECT
        reporting_date,
        obligor_id,
        SUM(ead) AS obligor_ead,
        ROW_NUMBER() OVER (
            PARTITION BY reporting_date
            ORDER BY SUM(ead) DESC, obligor_id ASC
        ) AS rn
    FROM portfolio_exposures
    GROUP BY reporting_date, obligor_id
),
top10_concentration AS (
    SELECT
        o.reporting_date,
        100.0 * SUM(CASE WHEN o.rn <= 10 THEN o.obligor_ead ELSE 0.0 END)
            / t.total_ead AS top10_concentration_pct
    FROM obligor_totals o
    JOIN period_totals t ON o.reporting_date = t.reporting_date
    GROUP BY o.reporting_date, t.total_ead
)
SELECT
    p.reporting_date,
    p.exposure_count,
    ROUND(CAST(p.total_ead AS NUMERIC), 2) AS total_ead,
    ROUND(CAST(p.npl_ratio_pct AS NUMERIC), 4) AS npl_ratio_pct,
    ROUND(CAST(p.el_rate_pct AS NUMERIC), 4) AS el_rate_pct,
    ROUND(CAST(p.stage2_share_pct AS NUMERIC), 4) AS stage2_share_pct,
    ROUND(CAST(p.high_risk_share_pct AS NUMERIC), 4) AS high_risk_share_pct,
    ROUND(CAST(c.top10_concentration_pct AS NUMERIC), 4) AS top10_concentration_pct,
    ROUND(CAST(p.collateral_coverage_pct AS NUMERIC), 4) AS collateral_coverage_pct
FROM period_totals p
JOIN top10_concentration c ON p.reporting_date = c.reporting_date
ORDER BY p.reporting_date ASC;

-- name: kri_threshold_breaches
SELECT
    reporting_date,
    kri_code,
    kri_name,
    ROUND(CAST(kri_value AS NUMERIC), 4) AS kri_value,
    unit,
    green_threshold,
    amber_threshold,
    red_threshold,
    direction,
    alert_status,
    calculated_at
FROM kri_history
WHERE alert_status IN ('RED', 'AMBER')
ORDER BY
    reporting_date DESC,
    CASE WHEN alert_status = 'RED' THEN 1 ELSE 2 END ASC,
    kri_code ASC;

-- name: kri_period_trends
SELECT
    reporting_date,
    kri_code,
    kri_name,
    ROUND(CAST(kri_value AS NUMERIC), 4) AS kri_value,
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
    LAG(alert_status) OVER (
        PARTITION BY kri_code ORDER BY reporting_date ASC
    ) AS prev_alert_status,
    alert_status
FROM kri_history
ORDER BY kri_code ASC, reporting_date ASC;

-- name: segment_risk_breakdown
SELECT
    reporting_date,
    segment,
    COUNT(*) AS exposure_count,
    ROUND(CAST(SUM(ead) AS NUMERIC), 2) AS total_ead,
    ROUND(CAST(SUM(pd * ead) / SUM(ead) AS NUMERIC), 6) AS weighted_pd,
    ROUND(CAST(SUM(lgd * ead) / SUM(ead) AS NUMERIC), 6) AS weighted_lgd,
    ROUND(CAST(SUM(expected_loss) AS NUMERIC), 2) AS total_expected_loss,
    ROUND(CAST(100.0 * SUM(expected_loss) / SUM(ead) AS NUMERIC), 4) AS el_rate_pct,
    ROUND(
        CAST(
            100.0 * SUM(CASE WHEN is_default = 1 THEN ead ELSE 0.0 END) / SUM(ead)
            AS NUMERIC
        ),
        4
    ) AS npl_ratio_pct
FROM portfolio_exposures
GROUP BY reporting_date, segment
ORDER BY reporting_date ASC, total_ead DESC;

-- name: stress_scenario_summary
WITH baseline_el AS (
    SELECT
        reporting_date,
        segment,
        expected_loss AS base_expected_loss
    FROM stress_test_results
    WHERE scenario_name = 'Baseline'
)
SELECT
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
LEFT JOIN baseline_el b
    ON s.reporting_date = b.reporting_date AND s.segment = b.segment
ORDER BY
    s.reporting_date DESC,
    CASE s.scenario_name
        WHEN 'Baseline' THEN 1
        WHEN 'Adverse' THEN 2
        ELSE 3
    END ASC,
    CASE WHEN s.segment = 'ALL' THEN 0 ELSE 1 END ASC,
    s.segment ASC;
