"""Shared pytest fixtures for Phase 1 tests."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src.data_generator import generate_synthetic_portfolio


@pytest.fixture()
def tmp_db_url(tmp_path: Path) -> str:
    db_file = tmp_path / "test_risk.db"
    return f"sqlite:///{db_file.as_posix()}"


@pytest.fixture()
def clean_sample_df() -> pd.DataFrame:
    return generate_synthetic_portfolio(
        n_exposures_per_period=25,
        periods=("2025-12-31", "2026-03-31"),
        seed=42,
        inject_anomalies=False,
    )


@pytest.fixture()
def single_valid_row() -> dict[str, object]:
    return {
        "reporting_date": "2026-06-30",
        "exposure_id": "EXP-00001",
        "obligor_id": "OBL-0001",
        "segment": "Corporate",
        "sector": "Manufacturing",
        "region": "Marmara",
        "internal_rating": "BBB",
        "ead": 1_000_000.0,
        "pd": 0.02,
        "lgd": 0.40,
        "days_past_due": 0,
        "ifrs9_stage": 1,
        "collateral_value": 800_000.0,
        "interest_rate": 0.08,
        "is_default": 0,
    }
