"""Phase 7 tests: Monte Carlo VaR/CVaR, IFRS 9 Lifetime ECL, Attribution, FastAPI API."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from src.attribution import compute_el_attribution
from src.ifrs9_ecl import compute_ifrs9_ecl
from src.monte_carlo import simulate_portfolio_losses
from src.run_all import run_full_pipeline


def test_monte_carlo_determinism_and_quantiles(clean_sample_df: pd.DataFrame) -> None:
    res_a = simulate_portfolio_losses(clean_sample_df, n_simulations=1000, seed=42)
    res_b = simulate_portfolio_losses(clean_sample_df, n_simulations=1000, seed=42)
    assert res_a["var_999"] == res_b["var_999"]
    assert res_a["var_95"] <= res_a["var_99"] <= res_a["var_999"]
    assert res_a["cvar_975"] >= res_a["var_95"]
    assert res_a["economic_capital_999"] >= 0.0
    assert res_a["obligor_count"] > 0


def test_ifrs9_lifetime_ecl_and_cliff_effect(single_valid_row: dict[str, object]) -> None:
    s1 = dict(single_valid_row, exposure_id="E1", ifrs9_stage=1, is_default=0, pd=0.04)
    s2 = dict(single_valid_row, exposure_id="E2", ifrs9_stage=2, is_default=0, pd=0.08)
    s3 = dict(single_valid_row, exposure_id="E3", ifrs9_stage=3, is_default=1, pd=1.0)
    df = pd.DataFrame([s1, s2, s3])

    res = compute_ifrs9_ecl(df, cliff_migration_share=0.25)
    assert res["total_ecl_lifetime"] >= res["total_ecl_12m"]
    assert res["cliff_uplift_amount"] > 0.0
    stage3_row = res["by_stage"][res["by_stage"]["ifrs9_stage"] == "Stage_3"].iloc[0]
    assert float(stage3_row["ifrs9_ecl"]) == pytest.approx(1_000_000.0 * 0.40, abs=0.01)


def test_el_attribution_is_exactly_additive(clean_sample_df: pd.DataFrame) -> None:
    df = clean_sample_df.copy()
    df["expected_loss"] = df["ead"] * df["pd"] * df["lgd"]
    attr = compute_el_attribution(df, "2025-12-31", "2026-03-31")
    seg_delta_sum = float(attr["by_segment"]["delta_el"].sum())
    assert seg_delta_sum == pytest.approx(float(attr["delta_total_el"]), abs=0.1)
    assert len(attr["narrative"]) >= 3


def test_fastapi_endpoints_end_to_end(
    tmp_path: Path,
    tmp_db_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_full_pipeline(
        database_url=tmp_db_url,
        force_generate=True,
        seed=42,
        report_dir=tmp_path / "reports",
        per_period=40,
        inject_anomalies=True,
    )
    monkeypatch.setenv("DATABASE_URL", tmp_db_url)

    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/kris/latest").status_code == 200
    assert client.get("/api/v1/kris/breaches").status_code == 200
    assert client.get("/api/v1/stress/summary").status_code == 200
    assert client.get("/api/v1/attribution/latest").status_code == 200
    assert client.get("/api/v1/ifrs9/ecl").status_code == 200

    mc_resp = client.get("/api/v1/economic-capital/monte-carlo?n_simulations=500")
    assert mc_resp.status_code == 200
    assert "var_999" in mc_resp.json()
    assert "losses" not in mc_resp.json()

    wi_resp = client.post(
        "/api/v1/stress/what-if",
        json={"pd_multiplier": 2.0, "lgd_add_on": 0.05},
    )
    assert wi_resp.status_code == 200
    assert wi_resp.json()["capital_impact_ratio"] > 0.0

    rev_resp = client.post(
        "/api/v1/stress/reverse",
        json={"target_capital_erosion_pct": 50.0},
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["status"] in {"SOLVED", "BREACHED_AT_BASE", "NOT_REACHED"}
