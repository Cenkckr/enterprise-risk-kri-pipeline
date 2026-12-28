"""Tests for deterministic synthetic portfolio generation."""

from __future__ import annotations

import pandas as pd

from src.config import REPORTING_DATES, REQUIRED_COLUMNS
from src.data_generator import generate_synthetic_portfolio
from src.quality_checks import run_quality_checks


def test_generator_is_deterministic() -> None:
    df_a = generate_synthetic_portfolio(n_exposures_per_period=40, seed=42, inject_anomalies=True)
    df_b = generate_synthetic_portfolio(n_exposures_per_period=40, seed=42, inject_anomalies=True)
    pd.testing.assert_frame_equal(df_a, df_b)


def test_clean_portfolio_passes_with_zero_quarantine() -> None:
    df = generate_synthetic_portfolio(n_exposures_per_period=50, seed=42, inject_anomalies=False)
    assert list(df.columns) == list(REQUIRED_COLUMNS)
    assert set(df["reporting_date"].unique()) == set(REPORTING_DATES)
    assert len(df) == 50 * len(REPORTING_DATES)

    report = run_quality_checks(df.astype(str), run_id="TEST-CLEAN", source_file="memory")
    assert report.quarantined_rows == 0
    assert report.valid_rows == len(df)
    assert report.status == "PASS"
    assert report.missing_value_count == 0
    assert report.schema_violation_count == 0


def test_anomaly_injection_creates_expected_defects() -> None:
    df = generate_synthetic_portfolio(n_exposures_per_period=100, seed=42, inject_anomalies=True)
    # 600 base rows + 2 injected duplicate PK rows
    assert len(df) == 602
    report = run_quality_checks(df.astype(str), run_id="TEST-ANOM", source_file="memory")
    assert report.quarantined_rows > 0
    assert report.missing_value_count == 3
    assert report.outlier_count >= 6
    assert report.consistency_violation_count >= 5
