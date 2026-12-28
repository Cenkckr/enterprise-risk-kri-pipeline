"""Phase 5 tests: BI SQL views, DAX library, GitHub CI, What-If & Reverse Stress Testing."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src.config import PROJECT_ROOT
from src.db import create_db_engine, query_dataframe
from src.run_all import run_full_pipeline
from src.stress_test import compute_reverse_stress_test, run_what_if_scenario


def test_bi_views_created_and_populated(tmp_path: Path, tmp_db_url: str) -> None:
    run_full_pipeline(
        database_url=tmp_db_url,
        force_generate=True,
        seed=42,
        report_dir=tmp_path / "reports",
        per_period=40,
        inject_anomalies=True,
    )
    engine = create_db_engine(tmp_db_url)
    try:
        for view_name in (
            "vw_fact_exposures",
            "vw_dim_obligor",
            "vw_kri_scorecard",
            "vw_stress_summary",
        ):
            df = query_dataframe(engine, f"SELECT * FROM {view_name}")
            assert not df.empty, f"BI view {view_name} returned no rows"
    finally:
        engine.dispose()


def test_dax_library_and_ci_workflow_contracts() -> None:
    dax_text = (PROJECT_ROOT / "bi" / "powerbi_measures.dax").read_text(encoding="utf-8")
    for measure in (
        "Total EAD =",
        "NPL Ratio (%) =",
        "KRI Traffic Light Color =",
        "Capital Buffer Erosion (%) =",
    ):
        assert measure in dax_text

    ci_text = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for token in ("postgres:16-alpine", "ruff check", "mypy", "pytest", "docker build"):
        assert token in ci_text


def test_what_if_scenario_baseline_and_monotonicity(clean_sample_df: pd.DataFrame) -> None:
    base = run_what_if_scenario(
        clean_sample_df,
        pd_multiplier=1.0,
        lgd_add_on=0.0,
        collateral_haircut=0.0,
        ead_ccf_shock=1.0,
    )
    assert base["capital_impact_ratio"] == 0.0
    assert base["incremental_el"] == 0.0

    stressed = run_what_if_scenario(
        clean_sample_df,
        pd_multiplier=2.0,
        lgd_add_on=0.05,
        collateral_haircut=0.10,
        ead_ccf_shock=1.05,
    )
    assert stressed["expected_loss"] > base["expected_loss"]
    assert stressed["capital_impact_ratio"] > 0.0
    assert not stressed["segment_breakdown"].empty

    higher_rho = run_what_if_scenario(
        clean_sample_df,
        pd_multiplier=2.0,
        lgd_add_on=0.05,
        collateral_haircut=0.10,
        ead_ccf_shock=1.05,
        rho_shift=0.08,
    )
    assert higher_rho["unexpected_loss"] > stressed["unexpected_loss"]


def test_reverse_stress_test_solver_and_edge_cases(clean_sample_df: pd.DataFrame) -> None:
    # Solved case
    solved = compute_reverse_stress_test(
        clean_sample_df,
        target_capital_erosion_pct=25.0,
        lgd_add_on=0.05,
        collateral_haircut=0.10,
        ead_ccf_shock=1.05,
        max_pd_multiplier=15.0,
    )
    assert solved["status"] == "SOLVED"
    assert solved["required_pd_multiplier"] is not None
    assert abs(float(solved["achieved_erosion_pct"]) - 25.0) <= 1.0

    # Breached at base
    breached = compute_reverse_stress_test(
        clean_sample_df,
        target_capital_erosion_pct=1.0,
        lgd_add_on=0.25,
        collateral_haircut=0.40,
        ead_ccf_shock=1.20,
    )
    assert breached["status"] == "BREACHED_AT_BASE"
    assert breached["required_pd_multiplier"] == 1.0

    # Not reached within max multiplier
    unreached = compute_reverse_stress_test(
        clean_sample_df,
        target_capital_erosion_pct=999.0,
        lgd_add_on=0.0,
        collateral_haircut=0.0,
        ead_ccf_shock=1.0,
        max_pd_multiplier=2.0,
    )
    assert unreached["status"] == "NOT_REACHED"
    assert unreached["required_pd_multiplier"] is None

    with pytest.raises(ValueError, match="target_capital_erosion_pct"):
        compute_reverse_stress_test(clean_sample_df, target_capital_erosion_pct=0.0)
