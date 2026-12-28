"""Phase 8 tests: Basel III RWA/RAROC/EVA, HHI/LEX limits, Holt KRI forecasting, API."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from src.concentration_limits import compute_hhi, evaluate_concentration_and_limits
from src.kri_forecasting import forecast_series_holt
from src.raroc_capital import compute_raroc_and_rwa
from src.run_all import run_full_pipeline


def test_raroc_rwa_additivity_and_pricing_sensitivity(clean_sample_df: pd.DataFrame) -> None:
    res = compute_raroc_and_rwa(clean_sample_df)
    assert res["total_rwa"] > 0.0
    assert res["cet1_ratio_pct"] > 0.0
    assert float(res["by_segment"]["total_ead"].sum()) == pytest.approx(
        float(res["total_ead"]), abs=0.2
    )
    assert float(res["by_segment"]["eva"].sum()) == pytest.approx(float(res["total_eva"]), abs=0.2)

    higher_rate_df = clean_sample_df.copy()
    higher_rate_df["interest_rate"] = higher_rate_df["interest_rate"] + 0.03
    res_hi = compute_raroc_and_rwa(higher_rate_df)
    assert res_hi["portfolio_raroc_pct"] > res["portfolio_raroc_pct"]


def test_hhi_and_basel_lex_limits(single_valid_row: dict[str, object]) -> None:
    assert compute_hhi(pd.Series([100.0])) == pytest.approx(10000.0)
    assert compute_hhi(pd.Series([10.0] * 10)) == pytest.approx(1000.0)

    # Single obligor = 100% of portfolio => > 25% of Tier-1 capital => RED breach
    single_df = pd.DataFrame([single_valid_row])
    conc = evaluate_concentration_and_limits(single_df)
    assert conc["obligor_hhi"] == pytest.approx(10000.0)
    assert conc["obligor_hhi_status"] == "RED"
    assert conc["breach_count"] >= 1


def test_holt_forecast_increasing_series_and_bounds() -> None:
    fc = forecast_series_holt([1.0, 2.0, 3.0, 4.0, 5.0], horizon=2)
    pts = fc["point_forecasts"]
    assert len(pts) == 2
    assert pts[1] > pts[0] > 4.5
    assert fc["lower_90"][0] <= pts[0] <= fc["upper_90"][0]

    single = forecast_series_holt([3.5], horizon=2)
    assert single["point_forecasts"] == [3.5, 3.5]


def test_phase8_api_endpoints_and_forecast_flag(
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
    r_raroc = client.get("/api/v1/capital/raroc")
    assert r_raroc.status_code == 200
    assert "portfolio_raroc_pct" in r_raroc.json()

    r_conc = client.get("/api/v1/limits/concentration")
    assert r_conc.status_code == 200
    assert "obligor_hhi" in r_conc.json()

    r_fc = client.get("/api/v1/kris/forecast?horizon=2")
    assert r_fc.status_code == 200
    assert r_fc.json()["is_forecast"] is True
    assert len(r_fc.json()["forecasts"]) > 0
