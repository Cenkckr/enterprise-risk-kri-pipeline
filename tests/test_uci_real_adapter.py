"""Offline tests for the UCI 30K real credit dataset adapter and benchmark report."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.adapters.uci_credit import fit_and_score_logistic_pd, map_uci_credit_dataframe
from src.config import PROJECT_ROOT, REQUIRED_COLUMNS
from src.etl import run_etl


def _make_uci_like_df(n: int = 300, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    pay_0 = rng.choice([-1, 0, 1, 2, 3], size=n, p=[0.20, 0.45, 0.15, 0.12, 0.08])
    limit_bal = rng.choice([50_000, 120_000, 200_000, 350_000], size=n).astype(float)
    bill_1 = np.maximum(0.0, limit_bal * rng.uniform(0.05, 0.95, size=n))
    pay_amt_1 = bill_1 * rng.uniform(0.0, 0.40, size=n)
    logit = -1.6 + 0.95 * pay_0 + 0.8 * (bill_1 / limit_bal)
    probs = 1.0 / (1.0 + np.exp(-logit))
    y = (rng.random(n) < probs).astype(int)

    return pd.DataFrame(
        {
            "ID": np.arange(1, n + 1),
            "LIMIT_BAL": limit_bal,
            "EDUCATION": rng.choice([1, 2, 3, 4], size=n),
            "PAY_0": pay_0,
            "PAY_2": np.clip(pay_0 - rng.integers(0, 2, size=n), -1, 3),
            "BILL_AMT1": bill_1,
            "PAY_AMT1": pay_amt_1,
            "default_next_month": y,
        }
    )


def test_uci_logistic_pd_and_canonical_mapping(tmp_path: Path, tmp_db_url: str) -> None:
    raw_df = _make_uci_like_df(n=300, seed=42)
    pd_scores, metrics = fit_and_score_logistic_pd(raw_df, seed=42)
    assert len(pd_scores) == 300
    assert (pd_scores > 0.0).all() and (pd_scores < 1.0).all()
    assert metrics["roc_auc"] is not None and float(metrics["roc_auc"]) > 0.65
    assert 0.0 <= float(metrics["brier_score"]) <= 0.30

    canonical = map_uci_credit_dataframe(raw_df, pd_scores, reporting_date="2026-06-30")
    assert list(canonical.columns) == list(REQUIRED_COLUMNS)
    assert int(canonical.isna().sum().sum()) == 0

    csv_path = tmp_path / "uci_canonical.csv"
    canonical.to_csv(csv_path, index=False)
    etl_res = run_etl(
        input_csv=csv_path,
        generate_if_missing=False,
        force_generate=False,
        database_url=tmp_db_url,
        quarantine_path=tmp_path / "q.csv",
        report_path=None,
    )
    assert etl_res["total_rows"] == 300
    assert etl_res["quarantined_rows"] == 0
    assert etl_res["status"] == "PASS"


def test_real_data_validation_report_exists_with_measured_metrics() -> None:
    report_path = PROJECT_ROOT / "reports" / "real_data_validation_report.md"
    assert report_path.exists()
    text = report_path.read_text(encoding="utf-8")
    for token in ("30,000", "ROC-AUC", "Gini", "Brier Score", "PASS"):
        assert token in text
