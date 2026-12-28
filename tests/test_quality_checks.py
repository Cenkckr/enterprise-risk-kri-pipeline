"""Unit tests for data quality checks and derived column computation."""

from __future__ import annotations

import pandas as pd
import pytest

from src.quality_checks import run_quality_checks


def test_missing_required_column_fails_schema(single_valid_row: dict[str, object]) -> None:
    df = pd.DataFrame([single_valid_row]).drop(columns=["pd"])
    report = run_quality_checks(df, run_id="TEST-SCHEMA", source_file="memory")
    assert report.status == "FAIL"
    assert report.quality_score == 0.0
    assert report.schema_violation_count == 1
    assert report.clean_df.empty
    assert any(i.check_type == "SCHEMA" and i.severity == "ERROR" for i in report.issues)


def test_expected_loss_and_null_ltv_when_collateral_zero(
    single_valid_row: dict[str, object],
) -> None:
    row_no_coll = dict(single_valid_row, exposure_id="EXP-00002", collateral_value=0.0)
    df = pd.DataFrame([single_valid_row, row_no_coll])
    report = run_quality_checks(df, run_id="TEST-DERIVED", source_file="memory")
    assert report.valid_rows == 2
    assert report.quarantined_rows == 0

    first = report.clean_df.iloc[0]
    second = report.clean_df.iloc[1]
    assert first["expected_loss"] == pytest.approx(1_000_000.0 * 0.02 * 0.40)
    assert first["ltv_ratio"] == pytest.approx(1.25)
    assert pd.isna(second["ltv_ratio"])


def test_missing_type_duplicate_domain_and_consistency_checks(
    single_valid_row: dict[str, object],
) -> None:
    rows = [
        # valid row
        dict(single_valid_row, exposure_id="EXP-01"),
        # duplicate of EXP-01
        dict(single_valid_row, exposure_id="EXP-01"),
        # missing pd
        dict(single_valid_row, exposure_id="EXP-02", pd=""),
        # invalid numeric type
        dict(single_valid_row, exposure_id="EXP-03", ead="not-a-number"),
        # invalid date format
        dict(single_valid_row, exposure_id="EXP-04", reporting_date="31-99-2026"),
        # negative ead & pd > 1
        dict(single_valid_row, exposure_id="EXP-05", ead=-500.0, pd=1.5),
        # DPD >= 90 but Stage 1 & is_default = 0
        dict(
            single_valid_row,
            exposure_id="EXP-06",
            days_past_due=95,
            ifrs9_stage=1,
            is_default=0,
        ),
        # Rating D but Stage 2 & is_default = 0
        dict(
            single_valid_row,
            exposure_id="EXP-07",
            internal_rating="D",
            ifrs9_stage=2,
            is_default=0,
        ),
        # 30 <= DPD < 90 and Stage 1 -> WARN, retained in clean_df
        dict(
            single_valid_row,
            exposure_id="EXP-08",
            days_past_due=45,
            ifrs9_stage=1,
            is_default=0,
        ),
    ]
    df = pd.DataFrame(rows).astype(str)
    report = run_quality_checks(df, run_id="TEST-RULES", source_file="memory")

    assert report.total_rows == 9
    assert report.valid_rows == 2
    assert report.quarantined_rows == 7
    check_types = {issue.check_type for issue in report.issues}
    assert {"MISSING", "TYPE", "DUPLICATE", "OUTLIER", "CONSISTENCY"}.issubset(check_types)
    assert any(
        i.check_type == "CONSISTENCY" and i.severity == "WARN" for i in report.issues
    )


def test_iqr_outlier_warning_retains_valid_row(single_valid_row: dict[str, object]) -> None:
    rows = [
        dict(single_valid_row, exposure_id=f"EXP-{i:03d}", ead=100_000.0 + i * 1_000.0)
        for i in range(1, 21)
    ]
    rows.append(dict(single_valid_row, exposure_id="EXP-999", ead=50_000_000.0))
    report = run_quality_checks(pd.DataFrame(rows), run_id="TEST-IQR", source_file="memory")
    assert report.quarantined_rows == 0
    assert report.valid_rows == 21
    assert any(
        i.check_type == "OUTLIER" and i.severity == "WARN" and i.column_name == "ead"
        for i in report.issues
    )
