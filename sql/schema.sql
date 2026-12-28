-- =============================================================================
-- Enterprise Risk, Stress Testing & KRI Monitoring Pipeline
-- Portable ANSI SQL Schema (PostgreSQL & SQLite compatible)
-- =============================================================================

CREATE TABLE IF NOT EXISTS portfolio_exposures (
    reporting_date DATE NOT NULL,
    exposure_id TEXT NOT NULL,
    obligor_id TEXT NOT NULL,
    segment TEXT NOT NULL CHECK (
        segment IN (
            'Corporate',
            'SME',
            'Retail_Mortgage',
            'Consumer',
            'Financial_Institutions'
        )
    ),
    sector TEXT NOT NULL,
    region TEXT NOT NULL,
    internal_rating TEXT NOT NULL CHECK (
        internal_rating IN ('AAA', 'AA', 'A', 'BBB', 'BB', 'B', 'CCC', 'D')
    ),
    ead DOUBLE PRECISION NOT NULL CHECK (ead > 0),
    pd DOUBLE PRECISION NOT NULL CHECK (pd >= 0.0 AND pd <= 1.0),
    lgd DOUBLE PRECISION NOT NULL CHECK (lgd >= 0.0 AND lgd <= 1.0),
    expected_loss DOUBLE PRECISION NOT NULL CHECK (expected_loss >= 0.0),
    days_past_due INTEGER NOT NULL CHECK (days_past_due >= 0),
    ifrs9_stage INTEGER NOT NULL CHECK (ifrs9_stage IN (1, 2, 3)),
    collateral_value DOUBLE PRECISION NOT NULL CHECK (collateral_value >= 0.0),
    ltv_ratio DOUBLE PRECISION CHECK (ltv_ratio IS NULL OR ltv_ratio >= 0.0),
    interest_rate DOUBLE PRECISION NOT NULL CHECK (interest_rate >= 0.0 AND interest_rate <= 1.0),
    is_default INTEGER NOT NULL CHECK (is_default IN (0, 1)),
    etl_run_id TEXT NOT NULL,
    PRIMARY KEY (reporting_date, exposure_id)
);

CREATE TABLE IF NOT EXISTS data_quality_runs (
    run_id TEXT PRIMARY KEY,
    run_timestamp TEXT NOT NULL,
    source_file TEXT NOT NULL,
    total_rows INTEGER NOT NULL,
    valid_rows INTEGER NOT NULL,
    quarantined_rows INTEGER NOT NULL,
    missing_value_count INTEGER NOT NULL,
    outlier_count INTEGER NOT NULL,
    schema_violation_count INTEGER NOT NULL,
    consistency_violation_count INTEGER NOT NULL,
    quality_score DOUBLE PRECISION NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PASS', 'WARN', 'FAIL'))
);

CREATE TABLE IF NOT EXISTS data_quality_issues (
    issue_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES data_quality_runs(run_id),
    check_type TEXT NOT NULL CHECK (
        check_type IN ('SCHEMA', 'MISSING', 'TYPE', 'OUTLIER', 'CONSISTENCY', 'DUPLICATE')
    ),
    severity TEXT NOT NULL CHECK (severity IN ('INFO', 'WARN', 'ERROR')),
    column_name TEXT NOT NULL,
    affected_rows INTEGER NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kri_history (
    kri_record_id TEXT PRIMARY KEY,
    reporting_date DATE NOT NULL,
    kri_code TEXT NOT NULL,
    kri_name TEXT NOT NULL,
    kri_value DOUBLE PRECISION NOT NULL,
    unit TEXT NOT NULL,
    green_threshold DOUBLE PRECISION NOT NULL,
    amber_threshold DOUBLE PRECISION NOT NULL,
    red_threshold DOUBLE PRECISION NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('HIGHER_IS_WORSE', 'LOWER_IS_WORSE')),
    alert_status TEXT NOT NULL CHECK (alert_status IN ('GREEN', 'AMBER', 'RED')),
    calculated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stress_test_results (
    result_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    reporting_date DATE NOT NULL,
    scenario_name TEXT NOT NULL CHECK (
        scenario_name IN ('Baseline', 'Adverse', 'Severely_Adverse')
    ),
    segment TEXT NOT NULL,
    total_ead DOUBLE PRECISION NOT NULL,
    stressed_pd_avg DOUBLE PRECISION NOT NULL,
    stressed_lgd_avg DOUBLE PRECISION NOT NULL,
    expected_loss DOUBLE PRECISION NOT NULL,
    unexpected_loss DOUBLE PRECISION NOT NULL,
    el_rate DOUBLE PRECISION NOT NULL,
    capital_impact_ratio DOUBLE PRECISION NOT NULL,
    calculated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_exposures_date ON portfolio_exposures (reporting_date);
CREATE INDEX IF NOT EXISTS idx_exposures_segment ON portfolio_exposures (segment);
CREATE INDEX IF NOT EXISTS idx_exposures_obligor ON portfolio_exposures (obligor_id);
CREATE INDEX IF NOT EXISTS idx_dq_issues_run ON data_quality_issues (run_id);
CREATE INDEX IF NOT EXISTS idx_kri_date_code ON kri_history (reporting_date, kri_code);
CREATE INDEX IF NOT EXISTS idx_stress_date_scenario ON stress_test_results (reporting_date, scenario_name);
