"""Unit and integration tests for macro credit stress testing."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import text

from src.config import SQL_KRI_QUERIES_PATH, STRESS_SCENARIOS
from src.db import create_db_engine, load_named_sql_queries, query_dataframe
from src.etl import run_etl
from src.kri_engine import run_kri_monitoring
from src.stress_test import compute_vasicek_ul, run_stress_test, simulate_scenario


def test_vasicek_ul_edge_cases_and_monotonicity() -> None:
    assert compute_vasicek_ul(1_000_000.0, 0.0, 0.45, 0.20) == 0.0
    assert compute_vasicek_ul(1_000_000.0, 1.0, 0.45, 0.20) == 0.0
    assert compute_vasicek_ul(0.0, 0.02, 0.45, 0.20) == 0.0

    ul_low = compute_vasicek_ul(1_000_000.0, 0.01, 0.45, 0.15)
    ul_high = compute_vasicek_ul(1_000_000.0, 0.05, 0.45, 0.15)
    assert ul_low > 0.0
    assert ul_high > ul_low

    with pytest.raises(ValueError, match="rho"):
        compute_vasicek_ul(1_000_000.0, 0.02, 0.45, 1.0)


def test_simulate_scenario_bounds_and_default_preservation(
    clean_sample_df: pd.DataFrame,
) -> None:
    default_row = clean_sample_df.iloc[[0]].copy()
    default_row["is_default"] = 1
    default_row["pd"] = 1.0
    test_df = pd.concat([clean_sample_df, default_row], ignore_index=True)

    adverse = next(s for s in STRESS_SCENARIOS if s.name == "Adverse")
    sim = simulate_scenario(test_df, adverse)
    assert (sim["stressed_pd"] >= 0.0).all() and (sim["stressed_pd"] <= 1.0).all()
    assert (sim["stressed_lgd"] >= 0.0).all() and (sim["stressed_lgd"] <= 1.0).all()
    defaulted = sim[sim["is_default"] == 1]
    assert (defaulted["stressed_pd"] == 1.0).all()
    assert (defaulted["stressed_ul"] == 0.0).all()


def test_stress_test_end_to_end_monotonicity_additivity_and_idempotency(
    tmp_path: Path,
    tmp_db_url: str,
) -> None:
    run_etl(
        input_csv=tmp_path / "raw.csv",
        force_generate=True,
        database_url=tmp_db_url,
        quarantine_path=tmp_path / "quarantine.csv",
        report_path=tmp_path / "dq.md",
        seed=42,
        inject_anomalies=True,
        per_period=100,
    )
    run_kri_monitoring(database_url=tmp_db_url)

    report_md = tmp_path / "phase2_report.md"
    first = run_stress_test(database_url=tmp_db_url, report_path=report_md)
    # 3 scenarios * (1 ALL + 5 segments) = 18 rows
    assert first["saved_rows"] == 18
    assert report_md.exists()

    by_scen = {row["scenario_name"]: row for row in first["scenarios"]}
    assert by_scen["Baseline"]["expected_loss"] < by_scen["Adverse"]["expected_loss"]
    assert by_scen["Adverse"]["expected_loss"] < by_scen["Severely_Adverse"]["expected_loss"]
    assert by_scen["Baseline"]["capital_impact_ratio"] == 0.0
    assert (
        0.0
        < by_scen["Adverse"]["capital_impact_ratio"]
        < by_scen["Severely_Adverse"]["capital_impact_ratio"]
    )

    # Idempotency check
    second = run_stress_test(database_url=tmp_db_url, report_path=report_md)
    assert second["saved_rows"] == 18

    queries = load_named_sql_queries(SQL_KRI_QUERIES_PATH)
    engine = create_db_engine(tmp_db_url)
    try:
        with engine.connect() as conn:
            total_rows = conn.execute(text("SELECT COUNT(*) FROM stress_test_results")).scalar_one()
        assert total_rows == 18

        summary_df = query_dataframe(engine, queries["stress_scenario_summary"])
        assert len(summary_df) == 18
        for scenario_name in ("Baseline", "Adverse", "Severely_Adverse"):
            sub = summary_df[summary_df["scenario_name"] == scenario_name]
            all_row = sub[sub["segment"] == "ALL"].iloc[0]
            seg_rows = sub[sub["segment"] != "ALL"]
            assert float(seg_rows["total_ead"].sum()) == pytest.approx(
                float(all_row["total_ead"]), abs=0.1
            )
            assert float(seg_rows["expected_loss"].sum()) == pytest.approx(
                float(all_row["expected_loss"]), abs=0.1
            )
            assert float(seg_rows["unexpected_loss"].sum()) == pytest.approx(
                float(all_row["unexpected_loss"]), abs=0.1
            )
    finally:
        engine.dispose()
