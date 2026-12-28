"""Model validation: IFRS 9 migration matrices, PSI drift, and PD backtesting."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import DEFAULT_MODEL_VAL_REPORT_PATH, VALID_RATINGS, get_database_url
from src.db import create_db_engine, init_schema, query_dataframe


def compute_stage_transition_matrix(
    exposures_df: pd.DataFrame,
    from_date: str,
    to_date: str,
) -> pd.DataFrame:
    """Compute row-normalized (%) IFRS 9 Stage 1/2/3 transition matrix between two dates."""
    stages = [1, 2, 3]
    labels = ["Stage_1", "Stage_2", "Stage_3"]
    left = exposures_df[exposures_df["reporting_date"].astype(str) == from_date][
        ["exposure_id", "ifrs9_stage"]
    ].rename(columns={"ifrs9_stage": "from_stage"})
    right = exposures_df[exposures_df["reporting_date"].astype(str) == to_date][
        ["exposure_id", "ifrs9_stage"]
    ].rename(columns={"ifrs9_stage": "to_stage"})
    merged = left.merge(right, on="exposure_id", how="inner")

    matrix = pd.DataFrame(0.0, index=labels, columns=labels)
    if merged.empty:
        return matrix

    for i, s_from in enumerate(stages):
        sub = merged[merged["from_stage"].astype(int) == s_from]
        if sub.empty:
            continue
        total = float(len(sub))
        for j, s_to in enumerate(stages):
            cnt = float((sub["to_stage"].astype(int) == s_to).sum())
            matrix.iloc[i, j] = round(100.0 * cnt / total, 2)
    return matrix


def compute_rating_transition_matrix(
    exposures_df: pd.DataFrame,
    from_date: str,
    to_date: str,
) -> pd.DataFrame:
    """Compute row-normalized (%) internal rating migration matrix (AAA..D)."""
    ratings = list(VALID_RATINGS)
    left = exposures_df[exposures_df["reporting_date"].astype(str) == from_date][
        ["exposure_id", "internal_rating"]
    ].rename(columns={"internal_rating": "from_rating"})
    right = exposures_df[exposures_df["reporting_date"].astype(str) == to_date][
        ["exposure_id", "internal_rating"]
    ].rename(columns={"internal_rating": "to_rating"})
    merged = left.merge(right, on="exposure_id", how="inner")

    matrix = pd.DataFrame(0.0, index=ratings, columns=ratings)
    if merged.empty:
        return matrix

    for r_from in ratings:
        sub = merged[merged["from_rating"].astype(str) == r_from]
        if sub.empty:
            continue
        total = float(len(sub))
        for r_to in ratings:
            cnt = float((sub["to_rating"].astype(str) == r_to).sum())
            matrix.loc[r_from, r_to] = round(100.0 * cnt / total, 2)
    return matrix


def compute_psi(
    expected: pd.Series[float],
    actual: pd.Series[float],
    n_bins: int = 10,
) -> dict[str, Any]:
    """Compute Population Stability Index (PSI) between baseline and current distributions."""
    exp_vals = expected.dropna().to_numpy(dtype=float)
    act_vals = actual.dropna().to_numpy(dtype=float)
    if len(exp_vals) == 0 or len(act_vals) == 0:
        return {"psi": 0.0, "status": "UNMEASURED", "alert_status": "GREEN"}

    quantiles = np.linspace(0.0, 1.0, max(2, n_bins) + 1)
    edges = np.unique(np.quantile(exp_vals, quantiles))
    if len(edges) < 2:
        return {"psi": 0.0, "status": "STABLE", "alert_status": "GREEN"}

    edges[0] = -np.inf
    edges[-1] = np.inf
    exp_hist, _ = np.histogram(exp_vals, bins=edges)
    act_hist, _ = np.histogram(act_vals, bins=edges)

    eps = 1e-4
    exp_pct = np.clip(exp_hist / max(1.0, float(exp_hist.sum())), eps, 1.0)
    act_pct = np.clip(act_hist / max(1.0, float(act_hist.sum())), eps, 1.0)
    psi_val = float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))
    psi_rounded = round(max(0.0, psi_val), 4)

    if psi_rounded >= 0.25:
        status, alert = "SIGNIFICANT_DRIFT", "RED"
    elif psi_rounded >= 0.10:
        status, alert = "MODERATE_DRIFT", "AMBER"
    else:
        status, alert = "STABLE", "GREEN"
    return {"psi": psi_rounded, "status": status, "alert_status": alert}


def _compute_roc_auc(y_true: np.ndarray, y_score: np.ndarray) -> float | None:
    """Compute ROC-AUC using exact rank-based Mann-Whitney U formula."""
    pos_mask = y_true == 1
    n_pos = int(pos_mask.sum())
    n_neg = int(len(y_true) - n_pos)
    if n_pos == 0 or n_neg == 0:
        return None
    ranks = pd.Series(y_score).rank(method="average").to_numpy(dtype=float)
    pos_rank_sum = float(ranks[pos_mask].sum())
    auc = (pos_rank_sum - (n_pos * (n_pos + 1) / 2.0)) / float(n_pos * n_neg)
    return round(float(np.clip(auc, 0.0, 1.0)), 4)


def compute_pd_backtest(exposures_df: pd.DataFrame) -> dict[str, Any]:
    """Compute PD calibration metrics, Brier score, ROC-AUC, Gini, and rating breakdown."""
    if exposures_df.empty:
        return {
            "sample_size": 0,
            "mean_predicted_pd_pct": 0.0,
            "observed_default_rate_pct": 0.0,
            "calibration_gap_pp": 0.0,
            "brier_score": 0.0,
            "roc_auc": None,
            "gini": None,
            "by_rating": pd.DataFrame(),
        }

    pds = exposures_df["pd"].to_numpy(dtype=float)
    defaults = exposures_df["is_default"].to_numpy(dtype=int)
    mean_pd_pct = round(float(np.mean(pds) * 100.0), 4)
    obs_dr_pct = round(float(np.mean(defaults) * 100.0), 4)
    brier = round(float(np.mean((pds - defaults) ** 2)), 6)
    auc = _compute_roc_auc(defaults, pds)
    gini = round(2.0 * auc - 1.0, 4) if auc is not None else None

    rating_rows: list[dict[str, Any]] = []
    for rating in VALID_RATINGS:
        sub = exposures_df[exposures_df["internal_rating"].astype(str) == rating]
        if sub.empty:
            continue
        sub_pds = sub["pd"].to_numpy(float)
        sub_defs = sub["is_default"].to_numpy(int)
        rating_rows.append(
            {
                "internal_rating": rating,
                "count": int(len(sub)),
                "mean_pd_pct": round(float(sub["pd"].mean() * 100.0), 4),
                "observed_dr_pct": round(float(sub["is_default"].mean() * 100.0), 4),
                "brier_score": round(float(((sub_pds - sub_defs) ** 2).mean()), 6),
            }
        )

    return {
        "sample_size": int(len(exposures_df)),
        "mean_predicted_pd_pct": mean_pd_pct,
        "observed_default_rate_pct": obs_dr_pct,
        "calibration_gap_pp": round(mean_pd_pct - obs_dr_pct, 4),
        "brier_score": brier,
        "roc_auc": auc,
        "gini": gini,
        "by_rating": pd.DataFrame(rating_rows),
    }


def _render_validation_markdown(result: dict[str, Any]) -> str:
    bt = result["pd_backtest"]
    lines = [
        "# Model Validasyon ve IFRS 9 Migrasyon Raporu",
        "",
        f"- **Üretim Zamanı (UTC):** `{result['calculated_at']}`",
        f"- **Baseline / Güncel Dönem:** `{result['baseline_date']}` → `{result['latest_date']}`",
        f"- **Migrasyon Çift Dönemi:** `{result['prev_date']}` → `{result['latest_date']}`",
        "",
        "## 1. Popülasyon Kayması (PSI) & PD Backtesting",
        "",
        "| Metrik | Değer | Durum |",
        "| --- | ---: | --- |",
        f"| PD PSI | {result['pd_psi']['psi']:.4f} | **{result['pd_psi']['status']}** |",
        f"| EAD PSI | {result['ead_psi']['psi']:.4f} | **{result['ead_psi']['status']}** |",
        f"| Ortalama Öngörülen PD (%) | {bt['mean_predicted_pd_pct']:.2f}% | — |",
        f"| Gerçekleşen Temerrüt Oranı (%) | {bt['observed_default_rate_pct']:.2f}% | — |",
        f"| Kalibrasyon Farkı (puan) | {bt['calibration_gap_pp']:+.2f} | — |",
        f"| Brier Score | {bt['brier_score']:.6f} | — |",
        f"| ROC-AUC / Gini | {bt['roc_auc']} / {bt['gini']} | — |",
        "",
        "## 2. IFRS 9 Stage Geçiş Matrisi (%)",
        "",
        "| Kaynak \\ Hedef | Stage_1 | Stage_2 | Stage_3 |",
        "| --- | ---: | ---: | ---: |",
    ]
    stage_mat: pd.DataFrame = result["stage_transition"]
    for idx_label, row in stage_mat.iterrows():
        lines.append(
            f"| `{idx_label}` | {row['Stage_1']:.2f}% | "
            f"{row['Stage_2']:.2f}% | {row['Stage_3']:.2f}% |"
        )
    lines.append("")
    return "\n".join(lines)


def run_model_validation(
    database_url: str | None = None,
    report_path: Path | None = None,
) -> dict[str, Any]:
    """Run PSI drift, IFRS 9/rating transition matrices, and PD backtesting from DB."""
    resolved_url = get_database_url(database_url)
    calculated_at = datetime.now(UTC).isoformat(timespec="seconds")

    engine = create_db_engine(resolved_url)
    try:
        init_schema(engine)
        exposures_df = query_dataframe(
            engine,
            """
            SELECT reporting_date, exposure_id, internal_rating, ead, pd,
                   ifrs9_stage, is_default
            FROM portfolio_exposures
            ORDER BY reporting_date ASC, exposure_id ASC
            """,
        )
    finally:
        engine.dispose()

    if exposures_df.empty:
        raise ValueError("portfolio_exposures is empty; run ETL before model validation.")

    dates = sorted(exposures_df["reporting_date"].astype(str).unique().tolist())
    baseline_date = dates[0]
    latest_date = dates[-1]
    prev_date = dates[-2] if len(dates) >= 2 else latest_date

    base_df = exposures_df[exposures_df["reporting_date"].astype(str) == baseline_date]
    latest_df = exposures_df[exposures_df["reporting_date"].astype(str) == latest_date]

    pd_psi = compute_psi(base_df["pd"].astype(float), latest_df["pd"].astype(float))
    ead_psi = compute_psi(base_df["ead"].astype(float), latest_df["ead"].astype(float))
    stage_transition = compute_stage_transition_matrix(exposures_df, prev_date, latest_date)
    rating_transition = compute_rating_transition_matrix(exposures_df, prev_date, latest_date)
    pd_backtest = compute_pd_backtest(latest_df)

    result: dict[str, Any] = {
        "calculated_at": calculated_at,
        "baseline_date": baseline_date,
        "prev_date": prev_date,
        "latest_date": latest_date,
        "pd_psi": pd_psi,
        "ead_psi": ead_psi,
        "stage_transition": stage_transition,
        "rating_transition": rating_transition,
        "pd_backtest": pd_backtest,
    }

    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(_render_validation_markdown(result), encoding="utf-8")
        result["report_path"] = str(report_path)
    else:
        result["report_path"] = None

    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run PD backtesting, PSI drift, and IFRS 9 migration analysis."
    )
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--report", type=Path, default=DEFAULT_MODEL_VAL_REPORT_PATH)
    args = parser.parse_args()

    out = run_model_validation(database_url=args.db_url, report_path=args.report)
    bt = out["pd_backtest"]
    print("=== Model Validation Summary ===")
    print(f"period: {out['baseline_date']} -> {out['latest_date']}")
    print(f"pd_psi: {out['pd_psi']['psi']} ({out['pd_psi']['status']})")
    print(f"ead_psi: {out['ead_psi']['psi']} ({out['ead_psi']['status']})")
    print(
        f"pd_backtest: pred={bt['mean_predicted_pd_pct']:.2f}% "
        f"obs={bt['observed_default_rate_pct']:.2f}% "
        f"brier={bt['brier_score']:.6f} auc={bt['roc_auc']} gini={bt['gini']}"
    )
    print(f"report_path: {out['report_path']}")


if __name__ == "__main__":
    main()
