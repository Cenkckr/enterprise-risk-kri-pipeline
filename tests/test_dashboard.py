"""Tests for Streamlit dashboard data loaders, Plotly figures, and AppTest smoke check."""

from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go
import pytest
from streamlit.testing.v1 import AppTest

from dashboard.app import (
    build_capital_impact_figure,
    build_kri_trend_figure,
    build_segment_el_figure,
    build_stress_comparison_figure,
    build_transition_heatmap,
    load_dashboard_data,
)
from src.etl import run_etl
from src.kri_engine import run_kri_monitoring
from src.stress_test import run_stress_test


def _seed_temp_db(tmp_path: Path, tmp_db_url: str) -> None:
    run_etl(
        input_csv=tmp_path / "raw.csv",
        force_generate=True,
        database_url=tmp_db_url,
        quarantine_path=tmp_path / "quarantine.csv",
        report_path=tmp_path / "dq.md",
        seed=42,
        inject_anomalies=True,
        per_period=50,
    )
    run_kri_monitoring(database_url=tmp_db_url)
    run_stress_test(database_url=tmp_db_url, report_path=tmp_path / "p2.md")


def test_dashboard_data_and_plotly_figures(tmp_path: Path, tmp_db_url: str) -> None:
    _seed_temp_db(tmp_path, tmp_db_url)
    data = load_dashboard_data(database_url=tmp_db_url)

    assert not data["quarterly_kris"].empty
    assert not data["kri_history"].empty
    assert not data["stress_summary"].empty

    latest_date = str(data["quarterly_kris"]["reporting_date"].max())
    stress_all = data["stress_summary"][
        (data["stress_summary"]["reporting_date"].astype(str) == latest_date)
        & (data["stress_summary"]["segment"] == "ALL")
    ]
    seg_df = data["segment_breakdown"][
        data["segment_breakdown"]["reporting_date"].astype(str) == latest_date
    ]

    import pandas as pd

    sample_mat = pd.DataFrame(
        [[80.0, 15.0, 5.0], [10.0, 70.0, 20.0], [0.0, 5.0, 95.0]],
        index=["Stage_1", "Stage_2", "Stage_3"],
        columns=["Stage_1", "Stage_2", "Stage_3"],
    )
    for fig in (
        build_kri_trend_figure(data["kri_history"], "KRI_NPL_RATIO"),
        build_stress_comparison_figure(stress_all),
        build_capital_impact_figure(stress_all),
        build_segment_el_figure(seg_df),
        build_transition_heatmap(sample_mat, "Stage Transition"),
    ):
        assert isinstance(fig, go.Figure)
        assert len(fig.data) >= 1


def test_streamlit_apptest_smoke(
    tmp_path: Path,
    tmp_db_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_temp_db(tmp_path, tmp_db_url)
    monkeypatch.setenv("DATABASE_URL", tmp_db_url)

    app_path = Path(__file__).resolve().parent.parent / "dashboard" / "app.py"
    at = AppTest.from_file(str(app_path))
    at.run(timeout=20)
    assert not at.exception
    assert len(at.metric) >= 5
    assert len(at.tabs) == 6
