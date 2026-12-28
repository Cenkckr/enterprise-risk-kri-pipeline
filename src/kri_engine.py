"""Key Risk Indicator (KRI) evaluation, threshold alerting, and trend tracking."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from typing import Any

from src.config import (
    KRI_DEFINITIONS,
    KRI_SOURCE_COLUMN_MAP,
    SQL_KRI_QUERIES_PATH,
    KRIDefinition,
    get_database_url,
)
from src.db import (
    create_db_engine,
    init_schema,
    load_named_sql_queries,
    query_dataframe,
    replace_kri_history,
)


def evaluate_kri_status(value: float, definition: KRIDefinition) -> str:
    """Classify a numeric KRI value as GREEN, AMBER, or RED against configured thresholds."""
    if definition.direction == "HIGHER_IS_WORSE":
        if value >= definition.red_threshold:
            return "RED"
        if value >= definition.amber_threshold:
            return "AMBER"
        return "GREEN"
    if definition.direction == "LOWER_IS_WORSE":
        if value < definition.red_threshold:
            return "RED"
        if value < definition.green_threshold:
            return "AMBER"
        return "GREEN"
    raise ValueError(f"Unsupported KRI direction: {definition.direction}")


def run_kri_monitoring(database_url: str | None = None) -> dict[str, Any]:
    """Compute quarterly KRIs via portable SQL, assign alert colors, and persist history."""
    resolved_db_url = get_database_url(database_url)
    queries = load_named_sql_queries(SQL_KRI_QUERIES_PATH)
    calculated_at = datetime.now(UTC).isoformat(timespec="seconds")

    engine = create_db_engine(resolved_db_url)
    try:
        init_schema(engine)
        quarterly_df = query_dataframe(engine, queries["quarterly_portfolio_kris"])
        if quarterly_df.empty:
            raise ValueError("portfolio_exposures is empty; run ETL before KRI monitoring.")

        dq_df = query_dataframe(
            engine,
            """
            SELECT quality_score
            FROM data_quality_runs
            ORDER BY run_timestamp DESC
            LIMIT 1
            """,
        )
        latest_dq_score: float | None = (
            float(dq_df.iloc[0]["quality_score"]) if not dq_df.empty else None
        )

        kri_by_code = {defn.code: defn for defn in KRI_DEFINITIONS}
        reporting_dates = sorted(quarterly_df["reporting_date"].astype(str).unique().tolist())
        latest_date = reporting_dates[-1]

        records: list[dict[str, Any]] = []
        for _, row in quarterly_df.iterrows():
            rdate = str(row["reporting_date"])
            for kri_code, source_col in KRI_SOURCE_COLUMN_MAP.items():
                defn = kri_by_code[kri_code]
                value = round(float(row[source_col]), 4)
                records.append(
                    {
                        "kri_record_id": f"{rdate}__{defn.code}",
                        "reporting_date": rdate,
                        "kri_code": defn.code,
                        "kri_name": defn.name,
                        "kri_value": value,
                        "unit": defn.unit,
                        "green_threshold": defn.green_threshold,
                        "amber_threshold": defn.amber_threshold,
                        "red_threshold": defn.red_threshold,
                        "direction": defn.direction,
                        "alert_status": evaluate_kri_status(value, defn),
                        "calculated_at": calculated_at,
                    }
                )

            if rdate == latest_date and latest_dq_score is not None:
                dq_defn = kri_by_code["KRI_DQ_SCORE"]
                dq_val = round(latest_dq_score, 4)
                records.append(
                    {
                        "kri_record_id": f"{rdate}__{dq_defn.code}",
                        "reporting_date": rdate,
                        "kri_code": dq_defn.code,
                        "kri_name": dq_defn.name,
                        "kri_value": dq_val,
                        "unit": dq_defn.unit,
                        "green_threshold": dq_defn.green_threshold,
                        "amber_threshold": dq_defn.amber_threshold,
                        "red_threshold": dq_defn.red_threshold,
                        "direction": dq_defn.direction,
                        "alert_status": evaluate_kri_status(dq_val, dq_defn),
                        "calculated_at": calculated_at,
                    }
                )

        saved_count = replace_kri_history(engine, records, reporting_dates)
        breaches_df = query_dataframe(engine, queries["kri_threshold_breaches"])
        trends_df = query_dataframe(engine, queries["kri_period_trends"])
    finally:
        engine.dispose()

    status_counts = {"GREEN": 0, "AMBER": 0, "RED": 0}
    latest_statuses: dict[str, str] = {}
    for rec in records:
        status = str(rec["alert_status"])
        status_counts[status] += 1
        if rec["reporting_date"] == latest_date:
            latest_statuses[str(rec["kri_code"])] = status

    latest_breaches_count = int(
        (breaches_df["reporting_date"].astype(str) == latest_date).sum()
        if not breaches_df.empty
        else 0
    )

    return {
        "database_url": resolved_db_url,
        "latest_date": latest_date,
        "reporting_dates": reporting_dates,
        "total_records": saved_count,
        "green_count": status_counts["GREEN"],
        "amber_count": status_counts["AMBER"],
        "red_count": status_counts["RED"],
        "active_breaches_count": int(len(breaches_df)),
        "latest_breaches_count": latest_breaches_count,
        "trend_rows": int(len(trends_df)),
        "latest_statuses": latest_statuses,
        "calculated_at": calculated_at,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run KRI threshold monitoring and persist alert history."
    )
    parser.add_argument("--db-url", type=str, default=None)
    args = parser.parse_args()

    result = run_kri_monitoring(database_url=args.db_url)
    print("=== Phase 2 KRI Monitoring Summary ===")
    for key in (
        "latest_date",
        "total_records",
        "green_count",
        "amber_count",
        "red_count",
        "active_breaches_count",
        "latest_breaches_count",
        "trend_rows",
    ):
        print(f"{key}: {result[key]}")
    print("latest_statuses:")
    for code, status in sorted(result["latest_statuses"].items()):
        print(f"  {code}: {status}")


if __name__ == "__main__":
    main()
