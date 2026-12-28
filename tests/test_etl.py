"""End-to-end tests for portable SQL schema and ETL pipeline."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import inspect, text

from src.db import create_db_engine, init_schema
from src.etl import run_etl


def test_schema_creates_all_five_tables(tmp_db_url: str) -> None:
    engine = create_db_engine(tmp_db_url)
    try:
        init_schema(engine)
        table_names = set(inspect(engine).get_table_names())
        assert {
            "portfolio_exposures",
            "data_quality_runs",
            "data_quality_issues",
            "kri_history",
            "stress_test_results",
        }.issubset(table_names)
    finally:
        engine.dispose()


def test_etl_end_to_end_and_idempotency(tmp_path: Path, tmp_db_url: str) -> None:
    raw_csv = tmp_path / "raw_portfolio.csv"
    quarantine_csv = tmp_path / "quarantined_rows.csv"
    report_md = tmp_path / "dq_report.md"

    first = run_etl(
        input_csv=raw_csv,
        force_generate=True,
        database_url=tmp_db_url,
        quarantine_path=quarantine_csv,
        report_path=report_md,
        seed=42,
        inject_anomalies=True,
        per_period=100,
    )
    assert first["total_rows"] == 602
    assert first["loaded_rows"] == first["valid_rows"]
    assert first["quarantined_rows"] > 0
    assert quarantine_csv.exists()
    assert report_md.exists()

    # Second run over the same CSV must not duplicate portfolio_exposures rows
    second = run_etl(
        input_csv=raw_csv,
        generate_if_missing=False,
        force_generate=False,
        database_url=tmp_db_url,
        quarantine_path=quarantine_csv,
        report_path=report_md,
        seed=42,
    )
    assert second["loaded_rows"] == first["loaded_rows"]

    engine = create_db_engine(tmp_db_url)
    try:
        with engine.connect() as conn:
            exp_count = conn.execute(text("SELECT COUNT(*) FROM portfolio_exposures")).scalar_one()
            run_count = conn.execute(text("SELECT COUNT(*) FROM data_quality_runs")).scalar_one()
            iss_count = conn.execute(text("SELECT COUNT(*) FROM data_quality_issues")).scalar_one()
        assert exp_count == first["valid_rows"]
        assert run_count == 2
        assert iss_count == first["issue_count"] + second["issue_count"]
    finally:
        engine.dispose()
