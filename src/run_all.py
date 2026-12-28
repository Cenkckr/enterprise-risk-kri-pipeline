"""Single-command end-to-end runner: ETL -> KRI -> Stress Test -> Executive Reports."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from src.alert_dispatcher import dispatch_kri_alerts
from src.config import DEFAULT_EXEC_REPORT_DIR
from src.etl import run_etl
from src.kri_engine import run_kri_monitoring
from src.model_validation import run_model_validation
from src.report_generator import generate_reports
from src.stress_test import run_stress_test


def run_full_pipeline(
    database_url: str | None = None,
    force_generate: bool = False,
    seed: int | None = None,
    report_dir: Path = DEFAULT_EXEC_REPORT_DIR,
    per_period: int = 500,
    inject_anomalies: bool = True,
) -> dict[str, Any]:
    """Execute all pipeline stages sequentially and return measured summaries."""
    etl_result = run_etl(
        generate_if_missing=True,
        force_generate=force_generate,
        database_url=database_url,
        report_path=report_dir / "phase1_data_quality_report.md",
        seed=seed,
        inject_anomalies=inject_anomalies,
        per_period=per_period,
    )
    kri_result = run_kri_monitoring(database_url=database_url)
    stress_result = run_stress_test(
        database_url=database_url,
        report_path=report_dir / "phase2_kri_stress_report.md",
    )
    report_result = generate_reports(
        database_url=database_url,
        output_dir=report_dir,
        basename="executive_risk_report",
    )
    validation_result = run_model_validation(
        database_url=database_url,
        report_path=report_dir / "model_validation_report.md",
    )
    alert_result = dispatch_kri_alerts(
        database_url=database_url,
        output_path=report_dir / "kri_alerts_payload.json",
        send=False,
    )
    return {
        "etl": etl_result,
        "kri": kri_result,
        "stress": stress_result,
        "reports": report_result,
        "validation": validation_result,
        "alerts": alert_result,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the full Enterprise Risk, KRI & Stress Testing pipeline."
    )
    parser.add_argument("--generate", action="store_true", help="Force regenerate synthetic data.")
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_EXEC_REPORT_DIR)
    parser.add_argument("--per-period", type=int, default=500)
    args = parser.parse_args()

    out = run_full_pipeline(
        database_url=args.db_url,
        force_generate=args.generate,
        seed=args.seed,
        report_dir=args.report_dir,
        per_period=args.per_period,
    )
    print("=== Full Pipeline Summary ===")
    print(
        f"ETL: total={out['etl']['total_rows']} valid={out['etl']['valid_rows']} "
        f"quarantined={out['etl']['quarantined_rows']} "
        f"score={out['etl']['quality_score']} status={out['etl']['status']}"
    )
    print(
        f"KRI: latest={out['kri']['latest_date']} total={out['kri']['total_records']} "
        f"G={out['kri']['green_count']} A={out['kri']['amber_count']} R={out['kri']['red_count']}"
    )
    print(
        f"Stress: date={out['stress']['reporting_date']} saved_rows={out['stress']['saved_rows']}"
    )
    print(
        f"Reports: md={out['reports']['markdown_path']} html={out['reports']['html_path']}"
    )
    print(
        f"Validation: pd_psi={out['validation']['pd_psi']['psi']} "
        f"({out['validation']['pd_psi']['status']}) "
        f"auc={out['validation']['pd_backtest']['roc_auc']}"
    )
    print(
        f"Alerts: count={out['alerts']['alert_count']} mode={out['alerts']['mode']}"
    )


if __name__ == "__main__":
    main()
