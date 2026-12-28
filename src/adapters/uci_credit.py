"""Real open-data benchmark adapter: UCI Default of Credit Card Clients (30,000 rows)."""

from __future__ import annotations

import argparse
import io
import time
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import PROJECT_ROOT, REQUIRED_COLUMNS
from src.etl import run_etl
from src.kri_engine import run_kri_monitoring
from src.model_validation import compute_pd_backtest
from src.raroc_capital import run_raroc_analysis
from src.stress_test import run_stress_test

UCI_CREDIT_ZIP_URL: str = (
    "https://archive.ics.uci.edu/static/public/350/default+of+credit+card+clients.zip"
)
DEFAULT_UCI_XLS_PATH: Path = PROJECT_ROOT / "data" / "uci_default_of_credit_card_clients.xls"
DEFAULT_UCI_BENCHMARK_DB: str = "sqlite:///data/uci_real_benchmark.db"
DEFAULT_UCI_CANONICAL_CSV: Path = PROJECT_ROOT / "data" / "uci_canonical_30k.csv"
DEFAULT_REAL_DATA_REPORT_PATH: Path = PROJECT_ROOT / "reports" / "real_data_validation_report.md"


def download_uci_credit_dataset(
    dest_xls: Path = DEFAULT_UCI_XLS_PATH,
    force: bool = False,
) -> Path:
    """Download the official UCI 350 ZIP archive and extract the .xls dataset."""
    if dest_xls.exists() and not force:
        return dest_xls

    req = urllib.request.Request(UCI_CREDIT_ZIP_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw_bytes = resp.read()

    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as archive:
        xls_members = [n for n in archive.namelist() if n.lower().endswith(".xls")]
        if not xls_members:
            raise ValueError(f"No .xls file found in UCI archive: {archive.namelist()}")
        dest_xls.parent.mkdir(parents=True, exist_ok=True)
        dest_xls.write_bytes(archive.read(xls_members[0]))
    return dest_xls


def load_uci_raw_dataframe(xls_path: Path = DEFAULT_UCI_XLS_PATH) -> pd.DataFrame:
    """Load raw UCI credit card default dataset from .xls using xlrd."""
    df = pd.read_excel(xls_path, header=1, engine="xlrd")
    rename_map = {col: str(col).strip() for col in df.columns}
    df = df.rename(columns=rename_map)
    if "default payment next month" in df.columns:
        df = df.rename(columns={"default payment next month": "default_next_month"})
    return df


def _build_feature_matrix(df: pd.DataFrame) -> np.ndarray:
    """Construct observable pre-default features without target leakage."""
    limit_bal = np.maximum(df["LIMIT_BAL"].to_numpy(dtype=float), 1.0)
    pay_0 = df["PAY_0"].to_numpy(dtype=float)
    past_pay_cols = [c for c in ("PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6") if c in df.columns]
    max_past_pay = (
        df[past_pay_cols].to_numpy(dtype=float).max(axis=1)
        if past_pay_cols
        else np.zeros(len(df), dtype=float)
    )
    bill_1 = df["BILL_AMT1"].to_numpy(dtype=float) if "BILL_AMT1" in df.columns else 0.0
    pay_amt_1 = df["PAY_AMT1"].to_numpy(dtype=float) if "PAY_AMT1" in df.columns else 0.0

    utilization = np.clip(bill_1 / limit_bal, -0.5, 2.0)
    log_limit = np.log1p(limit_bal)
    pay_ratio = np.clip(
        np.where(np.abs(bill_1) > 1.0, pay_amt_1 / np.maximum(bill_1, 1.0), 1.0),
        0.0,
        2.0,
    )
    return np.column_stack([pay_0, max_past_pay, utilization, log_limit, pay_ratio])


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35.0, 35.0)))


def _score_to_rating(pd_score: float) -> str:
    if pd_score < 0.08:
        return "AA"
    if pd_score < 0.14:
        return "A"
    if pd_score < 0.22:
        return "BBB"
    if pd_score < 0.35:
        return "BB"
    if pd_score < 0.55:
        return "B"
    return "CCC"


def fit_and_score_logistic_pd(
    raw_df: pd.DataFrame,
    seed: int = 42,
    train_ratio: float = 0.70,
    l2_reg: float = 1.0,
    n_iter: int = 400,
    learning_rate: float = 0.25,
) -> tuple[pd.Series[float], dict[str, Any]]:
    """Train leakage-free L2 logistic PD model (70/30 split) and evaluate on holdout."""
    x_all = _build_feature_matrix(raw_df)
    y_all = raw_df["default_next_month"].to_numpy(dtype=int)

    n_rows = len(raw_df)
    rng = np.random.default_rng(seed)
    perm = rng.permutation(n_rows)
    split_idx = int(n_rows * train_ratio)
    train_idx = perm[:split_idx]
    test_idx = perm[split_idx:]

    # Standardize strictly using training statistics
    x_train_raw = x_all[train_idx]
    mean = x_train_raw.mean(axis=0)
    std = np.where(x_train_raw.std(axis=0) > 1e-8, x_train_raw.std(axis=0), 1.0)

    x_train = np.column_stack([np.ones(len(train_idx)), (x_train_raw - mean) / std])
    x_test = np.column_stack([np.ones(len(test_idx)), (x_all[test_idx] - mean) / std])
    x_full = np.column_stack([np.ones(n_rows), (x_all - mean) / std])
    y_train = y_all[train_idx].astype(float)
    y_test = y_all[test_idx]

    weights = np.zeros(x_train.shape[1], dtype=float)
    n_train = float(len(train_idx))
    for _ in range(n_iter):
        preds = _sigmoid(x_train @ weights)
        reg = (l2_reg / n_train) * weights
        reg[0] = 0.0
        grad = (x_train.T @ (preds - y_train)) / n_train + reg
        weights -= learning_rate * grad

    test_scores = np.clip(_sigmoid(x_test @ weights), 0.001, 0.999)
    all_scores = np.clip(_sigmoid(x_full @ weights), 0.001, 0.999)

    holdout_df = pd.DataFrame(
        {
            "pd": test_scores,
            "is_default": y_test,
            "internal_rating": [_score_to_rating(float(p)) for p in test_scores],
        }
    )
    holdout_bt = compute_pd_backtest(holdout_df)
    metrics: dict[str, Any] = {
        "train_rows": int(len(train_idx)),
        "holdout_rows": int(len(test_idx)),
        "mean_predicted_pd_pct": holdout_bt["mean_predicted_pd_pct"],
        "observed_default_rate_pct": holdout_bt["observed_default_rate_pct"],
        "calibration_gap_pp": holdout_bt["calibration_gap_pp"],
        "brier_score": holdout_bt["brier_score"],
        "roc_auc": holdout_bt["roc_auc"],
        "gini": holdout_bt["gini"],
    }
    return pd.Series(all_scores, index=raw_df.index, name="pd_score"), metrics


def map_uci_credit_dataframe(
    raw_df: pd.DataFrame,
    pd_scores: pd.Series[float],
    reporting_date: str = "2026-06-30",
) -> pd.DataFrame:
    """Map UCI credit dataset rows into the canonical 15-column risk pipeline schema."""
    edu_sector_map = {1: "Technology", 2: "Financials", 3: "Retail_Trade", 4: "Healthcare"}
    region_cycle = ("Marmara", "Central_Anatolia", "Aegean", "Mediterranean", "Black_Sea")

    rows: list[dict[str, Any]] = []
    for idx, row in raw_df.iterrows():
        raw_id = int(row["ID"]) if "ID" in raw_df.columns else int(idx) + 1
        ead = float(max(float(row["LIMIT_BAL"]), 1.0))
        pd_val = float(np.clip(float(pd_scores.loc[idx]), 0.001, 0.999))
        is_default = int(row["default_next_month"])
        pay_0 = int(row["PAY_0"]) if "PAY_0" in raw_df.columns else 0
        edu = int(row["EDUCATION"]) if "EDUCATION" in raw_df.columns else 2

        if ead >= 300_000:
            segment = "Corporate"
            lgd = 0.42
            collateral = round(ead * 0.65, 2)
        elif ead >= 150_000:
            segment = "SME"
            lgd = 0.50
            collateral = round(ead * 0.40, 2)
        else:
            segment = "Consumer"
            lgd = 0.68
            collateral = 0.0

        if pay_0 >= 3:
            raw_dpd = 90
        elif pay_0 == 2:
            raw_dpd = 60
        elif pay_0 == 1:
            raw_dpd = 30
        else:
            raw_dpd = 0

        if is_default == 1 or raw_dpd >= 90:
            dpd = max(90, raw_dpd)
            stage = 3
            is_default_clean = 1
            rating = "D"
        elif raw_dpd >= 30:
            dpd = raw_dpd
            stage = 2
            is_default_clean = 0
            rating = _score_to_rating(pd_val)
        else:
            dpd = 0
            stage = 2 if pd_val >= 0.35 else 1
            is_default_clean = 0
            rating = _score_to_rating(pd_val)

        interest_rate = round(float(np.clip(0.06 + pd_val * 0.18, 0.05, 0.35)), 6)
        rows.append(
            {
                "reporting_date": reporting_date,
                "exposure_id": f"UCI-{raw_id:05d}",
                "obligor_id": f"UCI-OBL-{raw_id:05d}",
                "segment": segment,
                "sector": edu_sector_map.get(edu, "Retail_Trade"),
                "region": region_cycle[raw_id % len(region_cycle)],
                "internal_rating": rating,
                "ead": round(ead, 2),
                "pd": round(pd_val, 6),
                "lgd": lgd,
                "days_past_due": dpd,
                "ifrs9_stage": stage,
                "collateral_value": collateral,
                "interest_rate": interest_rate,
                "is_default": is_default_clean,
            }
        )

    return pd.DataFrame(rows, columns=list(REQUIRED_COLUMNS))


def _render_real_data_report(summary: dict[str, Any]) -> str:
    bt = summary["holdout_pd_backtest"]
    etl = summary["etl"]
    kri = summary["kri"]
    stress = summary["stress"]
    raroc = summary["raroc"]
    timings = summary["timings_sec"]

    lines = [
        "# Gerçek Açık Veri Doğrulama Raporu — UCI Default of Credit Card Clients (30.000 Kredi)",
        "",
        f"- **Çalışma Zamanı (UTC):** `{summary['generated_at']}`",
        f"- **Kaynak:** {UCI_CREDIT_ZIP_URL} (Yeh & Lien, 2009)",
        f"- **Toplam Gerçek Kayıt:** **{summary['raw_rows']:,}**",
        "",
        "## 1. Sızıntısız (Leakage-Free) Holdout PD Kalibrasyonu (%70/%30)",
        "",
        "| Metrik | Holdout Değeri |",
        "| --- | ---: |",
        f"| Eğitim / Holdout Satır Sayısı | {bt['train_rows']:,} / {bt['holdout_rows']:,} |",
        f"| Ortalama Öngörülen PD (%) | {bt['mean_predicted_pd_pct']:.2f}% |",
        f"| Gerçekleşen Temerrüt Oranı (%) | {bt['observed_default_rate_pct']:.2f}% |",
        f"| Kalibrasyon Farkı (puan) | {bt['calibration_gap_pp']:+.2f} |",
        f"| Brier Score | {bt['brier_score']:.6f} |",
        f"| **ROC-AUC (Out-of-Sample)** | **{bt['roc_auc']:.4f}** |",
        f"| **Gini Katsayısı** | **{bt['gini']:.4f}** |",
        "",
        "## 2. ETL & Veri Kalitesi Sonuçları (30.000 Gerçek Satır)",
        "",
        "| Metrik | Ölçülen Değer |",
        "| --- | ---: |",
        (
            f"| Toplam / Temiz / Karantina | {etl['total_rows']:,} / "
            f"{etl['valid_rows']:,} / {etl['quarantined_rows']:,} |"
        ),
        f"| İstatistiksel Aykırı / Domain İhlali | {etl['outlier_count']} |",
        f"| Tutarlılık Uyarısı/İhlali | {etl['consistency_violation_count']} |",
        f"| Kalite Skoru / Durum | **{etl['quality_score']:.2f}** (`{etl['status']}`) |",
        "",
        "## 3. Gerçek Veri KRI & Stres Testi Özeti",
        "",
        (
            f"- **KRI Dağılımı:** {kri['green_count']} `GREEN`, "
            f"{kri['amber_count']} `AMBER`, {kri['red_count']} `RED`"
        ),
        "",
        (
            "| Senaryo | Toplam EAD | Ağ. PD (%) | EL | UL (Vasicek 99.9%) | "
            "EL Oranı (%) | Sermaye Etkisi (%) |"
        ),
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in stress["scenarios"]:
        lines.append(
            f"| `{s['scenario_name']}` | {s['total_ead']:,.2f} | "
            f"{s['stressed_pd_avg'] * 100:.2f} | {s['expected_loss']:,.2f} | "
            f"{s['unexpected_loss']:,.2f} | {s['el_rate']:.2f} | {s['capital_impact_ratio']:.2f} |"
        )

    lines.extend(
        [
            "",
            "## 4. Basel III RWA / RAROC & Performans Ölçümü",
            "",
            (
                f"- **Toplam RWA:** {raroc['total_rwa']:,.2f} "
                f"(Yoğunluk: {raroc['rwa_density_pct']:.2f}%)"
            ),
            (
                f"- **CET1 Oranı:** {raroc['cet1_ratio_pct']:.2f}% | "
                f"**RAROC:** {raroc['portfolio_raroc_pct']:.2f}%"
            ),
            "",
            "| Aşama | Süre (sn) |",
            "| --- | ---: |",
            f"| Veri Okuma & PD Modeli (70/30) | {timings['load_and_pd']:.2f} |",
            f"| ETL & SQLite Yükleme (30.000 satır) | {timings['etl']:.2f} |",
            f"| KRI SQL Hesaplama | {timings['kri']:.2f} |",
            f"| Stres Testi (3 senaryo × 30.000 satır) | {timings['stress']:.2f} |",
            f"| Basel III RWA / RAROC | {timings['raroc']:.2f} |",
            f"| **Toplam Duvar Saati Süresi** | **{timings['total']:.2f}** |",
            "",
        ]
    )
    return "\n".join(lines)


def run_uci_real_benchmark(
    xls_path: Path = DEFAULT_UCI_XLS_PATH,
    download: bool = True,
    database_url: str = DEFAULT_UCI_BENCHMARK_DB,
    canonical_csv: Path = DEFAULT_UCI_CANONICAL_CSV,
    report_path: Path | None = DEFAULT_REAL_DATA_REPORT_PATH,
) -> dict[str, Any]:
    """Run the full risk pipeline on the real 30,000-row UCI credit dataset."""
    t_total = time.perf_counter()
    if download:
        download_uci_credit_dataset(xls_path)

    t0 = time.perf_counter()
    raw_df = load_uci_raw_dataframe(xls_path)
    pd_scores, holdout_metrics = fit_and_score_logistic_pd(raw_df)
    canonical_df = map_uci_credit_dataframe(raw_df, pd_scores)
    canonical_csv.parent.mkdir(parents=True, exist_ok=True)
    canonical_df.to_csv(canonical_csv, index=False)
    t_load_pd = time.perf_counter() - t0

    t1 = time.perf_counter()
    etl_res = run_etl(
        input_csv=canonical_csv,
        generate_if_missing=False,
        force_generate=False,
        database_url=database_url,
        quarantine_path=canonical_csv.parent / "uci_quarantined.csv",
        report_path=None,
    )
    t_etl = time.perf_counter() - t1

    t2 = time.perf_counter()
    kri_res = run_kri_monitoring(database_url=database_url)
    t_kri = time.perf_counter() - t2

    t3 = time.perf_counter()
    stress_res = run_stress_test(database_url=database_url, report_path=None)
    t_stress = time.perf_counter() - t3

    t4 = time.perf_counter()
    raroc_res = run_raroc_analysis(database_url=database_url)
    t_raroc = time.perf_counter() - t4

    summary: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "raw_rows": int(len(raw_df)),
        "holdout_pd_backtest": holdout_metrics,
        "etl": etl_res,
        "kri": kri_res,
        "stress": stress_res,
        "raroc": raroc_res,
        "timings_sec": {
            "load_and_pd": round(t_load_pd, 2),
            "etl": round(t_etl, 2),
            "kri": round(t_kri, 2),
            "stress": round(t_stress, 2),
            "raroc": round(t_raroc, 2),
            "total": round(time.perf_counter() - t_total, 2),
        },
    }

    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(_render_real_data_report(summary), encoding="utf-8")
        summary["report_path"] = str(report_path)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download & benchmark the real 30K UCI Credit Card Default dataset."
    )
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--xls-path", type=Path, default=DEFAULT_UCI_XLS_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REAL_DATA_REPORT_PATH)
    args = parser.parse_args()

    out = run_uci_real_benchmark(
        xls_path=args.xls_path,
        download=args.download,
        report_path=args.report,
    )
    bt = out["holdout_pd_backtest"]
    print("=== UCI 30K Real Data Benchmark Summary ===")
    print(f"raw_rows: {out['raw_rows']}")
    print(
        f"holdout ({bt['holdout_rows']} rows): ROC-AUC={bt['roc_auc']} Gini={bt['gini']} "
        f"Brier={bt['brier_score']} DR={bt['observed_default_rate_pct']}%"
    )
    print(
        f"etl: valid={out['etl']['valid_rows']} quarantined={out['etl']['quarantined_rows']} "
        f"score={out['etl']['quality_score']} ({out['etl']['status']})"
    )
    print(f"total_time_sec: {out['timings_sec']['total']}")
    print(f"report_path: {out.get('report_path')}")


if __name__ == "__main__":
    main()
