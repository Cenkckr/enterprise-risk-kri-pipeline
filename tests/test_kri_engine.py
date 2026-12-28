"""Unit and integration tests for KRI SQL queries and threshold alerting."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text

from src.config import SQL_KRI_QUERIES_PATH, KRIDefinition
from src.db import create_db_engine, load_named_sql_queries, query_dataframe
from src.etl import run_etl
from src.kri_engine import evaluate_kri_status, run_kri_monitoring


def test_evaluate_kri_status_boundaries() -> None:
    higher_worse = KRIDefinition(
        code="KRI_TEST_HIGH",
        name="Test Higher Worse",
        unit="pct",
        green_threshold=3.0,
        amber_threshold=3.0,
        red_threshold=5.0,
        direction="HIGHER_IS_WORSE",
    )
    assert evaluate_kri_status(2.99, higher_worse) == "GREEN"
    assert evaluate_kri_status(3.0, higher_worse) == "AMBER"
    assert evaluate_kri_status(4.99, higher_worse) == "AMBER"
    assert evaluate_kri_status(5.0, higher_worse) == "RED"

    lower_worse = KRIDefinition(
        code="KRI_TEST_LOW",
        name="Test Lower Worse",
        unit="pct",
        green_threshold=90.0,
        amber_threshold=88.0,
        red_threshold=88.0,
        direction="LOWER_IS_WORSE",
    )
    assert evaluate_kri_status(90.0, lower_worse) == "GREEN"
    assert evaluate_kri_status(89.99, lower_worse) == "AMBER"
    assert evaluate_kri_status(88.0, lower_worse) == "AMBER"
    assert evaluate_kri_status(87.99, lower_worse) == "RED"

    invalid = KRIDefinition("X", "X", "u", 1.0, 2.0, 3.0, "SIDEWAYS")
    with pytest.raises(ValueError, match="Unsupported KRI direction"):
        evaluate_kri_status(1.0, invalid)


def test_named_sql_queries_parse_all_five() -> None:
    queries = load_named_sql_queries(SQL_KRI_QUERIES_PATH)
    expected = {
        "quarterly_portfolio_kris",
        "kri_threshold_breaches",
        "kri_period_trends",
        "segment_risk_breakdown",
        "stress_scenario_summary",
    }
    assert expected.issubset(set(queries.keys()))


def test_kri_monitoring_end_to_end_and_idempotency(tmp_path: Path, tmp_db_url: str) -> None:
    run_etl(
        input_csv=tmp_path / "raw.csv",
        force_generate=True,
        database_url=tmp_db_url,
        quarantine_path=tmp_path / "quarantine.csv",
        report_path=tmp_path / "dq.md",
        seed=42,
        inject_anomalies=True,
        per_period=60,
    )

    first = run_kri_monitoring(database_url=tmp_db_url)
    # 6 quarters * 6 portfolio KRIs + 1 latest DQ score KRI = 37
    assert first["total_records"] == 37
    assert first["green_count"] + first["amber_count"] + first["red_count"] == 37
    assert "KRI_DQ_SCORE" in first["latest_statuses"]

    second = run_kri_monitoring(database_url=tmp_db_url)
    assert second["total_records"] == first["total_records"]

    queries = load_named_sql_queries(SQL_KRI_QUERIES_PATH)
    engine = create_db_engine(tmp_db_url)
    try:
        with engine.connect() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM kri_history")).scalar_one()
        assert count == 37
        breaches = query_dataframe(engine, queries["kri_threshold_breaches"])
        trends = query_dataframe(engine, queries["kri_period_trends"])
        seg_df = query_dataframe(engine, queries["segment_risk_breakdown"])
        assert len(breaches) == first["amber_count"] + first["red_count"]
        assert len(trends) == 37
        assert not seg_df.empty
    finally:
        engine.dispose()
