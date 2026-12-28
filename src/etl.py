"""ETL pipeline: ingest raw credit risk CSV, validate quality, quarantine defects, load DB."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd

from src.config import (
    DEFAULT_DQ_REPORT_PATH,
    DEFAULT_QUARANTINE_CSV,
    DEFAULT_RAW_CSV,
    get_data_seed,
    get_database_url,
)
from src.data_generator import generate_synthetic_portfolio
from src.db import (
    create_db_engine,
    init_schema,
    replace_portfolio_exposures,
    save_quality_run,
)
from src.quality_checks import run_quality_checks


def run_etl(
    input_csv: Path | None = None,
    generate_if_missing: bool = True,
    force_generate: bool = False,
    database_url: str | None = None,
    quarantine_path: Path | None = None,
    report_path: Path | None = None,
    seed: int | None = None,
    inject_anomalies: bool = True,
    per_period: int = 500,
) -> dict[str, Any]:
    """Execute the full Phase 1 ETL and data quality workflow."""
    csv_path = input_csv or DEFAULT_RAW_CSV
    q_path = quarantine_path or DEFAULT_QUARANTINE_CSV
    resolved_seed = get_data_seed(seed)
    resolved_db_url = get_database_url(database_url)

    if force_generate or (generate_if_missing and not csv_path.exists()):
        generated_df = generate_synthetic_portfolio(
            n_exposures_per_period=per_period,
            seed=resolved_seed,
            inject_anomalies=inject_anomalies,
        )
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        generated_df.to_csv(csv_path, index=False)

    if not csv_path.exists():
        raise FileNotFoundError(f"Input CSV not found: {csv_path}")

    # Read raw values as strings so quality_checks performs authentic type validation
    raw_df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    run_id = f"ETL-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:6]}"
    report = run_quality_checks(raw_df=raw_df, run_id=run_id, source_file=str(csv_path))

    engine = create_db_engine(resolved_db_url)
    try:
        init_schema(engine)
        save_quality_run(
            engine=engine,
            summary=report.to_summary_dict(),
            issues=[issue.to_dict() for issue in report.issues],
        )
        loaded_rows = replace_portfolio_exposures(engine, report.clean_df)
    finally:
        engine.dispose()

    if not report.quarantine_df.empty:
        q_path.parent.mkdir(parents=True, exist_ok=True)
        report.quarantine_df.to_csv(q_path, index=False)

    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report.to_markdown(), encoding="utf-8")

    summary = report.to_summary_dict()
    summary["loaded_rows"] = loaded_rows
    summary["database_url"] = resolved_db_url
    summary["quarantine_path"] = str(q_path) if not report.quarantine_df.empty else None
    summary["report_path"] = str(report_path) if report_path is not None else None
    summary["issue_count"] = len(report.issues)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Enterprise Risk ETL & Data Quality Pipeline."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_RAW_CSV)
    parser.add_argument("--generate", action="store_true", help="Force regenerate synthetic CSV.")
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--quarantine", type=Path, default=DEFAULT_QUARANTINE_CSV)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--per-period", type=int, default=500)
    parser.add_argument("--no-anomalies", action="store_true")
    args = parser.parse_args()

    result = run_etl(
        input_csv=args.input,
        generate_if_missing=True,
        force_generate=args.generate,
        database_url=args.db_url,
        quarantine_path=args.quarantine,
        report_path=args.report if args.report is not None else DEFAULT_DQ_REPORT_PATH,
        seed=args.seed,
        inject_anomalies=not args.no_anomalies,
        per_period=args.per_period,
    )
    print("=== Phase 1 ETL Summary ===")
    for key in (
        "run_id",
        "source_file",
        "total_rows",
        "valid_rows",
        "quarantined_rows",
        "loaded_rows",
        "missing_value_count",
        "outlier_count",
        "schema_violation_count",
        "consistency_violation_count",
        "quality_score",
        "status",
        "issue_count",
        "quarantine_path",
        "report_path",
    ):
        print(f"{key}: {result[key]}")


if __name__ == "__main__":
    main()
