"""Phase 6 tests: PostgreSQL ROUND portability, validation, adapter, alerts, Cloud config."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import pytest

from src.adapters.lending_club import convert_lending_club_csv
from src.alert_dispatcher import dispatch_kri_alerts
from src.config import PROJECT_ROOT
from src.etl import run_etl
from src.model_validation import (
    compute_pd_backtest,
    compute_psi,
    compute_stage_transition_matrix,
    run_model_validation,
)
from src.run_all import run_full_pipeline


def test_sql_round_calls_use_explicit_numeric_cast_for_postgresql() -> None:
    for rel_path in ("sql/bi_views.sql", "sql/kri_queries.sql"):
        sql_text = (PROJECT_ROOT / rel_path).read_text(encoding="utf-8")
        bad_rounds = re.findall(r"ROUND\((?!\s*CAST\()", sql_text, flags=re.IGNORECASE)
        assert not bad_rounds, f"Found uncast ROUND() in {rel_path}: {bad_rounds}"


def test_psi_transition_and_backtest_metrics(clean_sample_df: pd.DataFrame) -> None:
    identical = compute_psi(clean_sample_df["pd"], clean_sample_df["pd"])
    assert identical["psi"] == pytest.approx(0.0, abs=1e-4)
    assert identical["status"] == "STABLE"

    shifted = compute_psi(clean_sample_df["pd"], clean_sample_df["pd"] * 10.0)
    assert shifted["psi"] >= 0.25
    assert shifted["status"] == "SIGNIFICANT_DRIFT"

    stage_mat = compute_stage_transition_matrix(clean_sample_df, "2025-12-31", "2026-03-31")
    assert list(stage_mat.columns) == ["Stage_1", "Stage_2", "Stage_3"]
    for _, row in stage_mat.iterrows():
        row_sum = float(row.sum())
        assert row_sum == 0.0 or row_sum == pytest.approx(100.0, abs=0.2)

    bt = compute_pd_backtest(clean_sample_df)
    assert 0.0 <= float(bt["brier_score"]) <= 1.0
    if bt["roc_auc"] is not None:
        assert 0.0 <= float(bt["roc_auc"]) <= 1.0


def test_lending_club_adapter_feeds_etl_cleanly(tmp_path: Path, tmp_db_url: str) -> None:
    sample_csv = PROJECT_ROOT / "data" / "sample_lending_club.csv"
    assert sample_csv.exists()
    canonical_csv = tmp_path / "lending_club_canonical.csv"

    conv = convert_lending_club_csv(sample_csv, canonical_csv, reporting_date="2026-06-30")
    assert conv["rows_converted"] == 20
    assert canonical_csv.exists()

    etl_res = run_etl(
        input_csv=canonical_csv,
        generate_if_missing=False,
        force_generate=False,
        database_url=tmp_db_url,
        quarantine_path=tmp_path / "q.csv",
        report_path=tmp_path / "dq.md",
    )
    assert etl_res["total_rows"] == 20
    assert etl_res["quarantined_rows"] == 0
    assert etl_res["status"] == "PASS"


def test_validation_and_alert_dispatcher_end_to_end(tmp_path: Path, tmp_db_url: str) -> None:
    run_full_pipeline(
        database_url=tmp_db_url,
        force_generate=True,
        seed=42,
        report_dir=tmp_path / "reports",
        per_period=50,
        inject_anomalies=True,
    )
    val = run_model_validation(
        database_url=tmp_db_url,
        report_path=tmp_path / "reports" / "val.md",
    )
    assert Path(str(val["report_path"])).exists()
    assert val["pd_backtest"]["sample_size"] == 50

    payload_file = tmp_path / "reports" / "alerts.json"
    alert_res = dispatch_kri_alerts(
        database_url=tmp_db_url,
        output_path=payload_file,
        send=False,
    )
    assert alert_res["mode"] == "dry_run"
    assert alert_res["delivered"] is False
    assert payload_file.exists()

    payload = json.loads(payload_file.read_text(encoding="utf-8"))
    assert "slack_blocks" in payload
    assert "teams_facts" in payload


def test_streamlit_cloud_theme_config_exists() -> None:
    cfg_path = PROJECT_ROOT / ".streamlit" / "config.toml"
    assert cfg_path.exists()
    cfg_text = cfg_path.read_text(encoding="utf-8")
    assert "[theme]" in cfg_text
    assert "headless = true" in cfg_text
