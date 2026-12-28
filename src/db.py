"""Database engine management, portable schema initialization, and persistence."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import make_url

from src.config import SQL_BI_VIEWS_PATH, SQL_SCHEMA_PATH, get_database_url


def _split_sql_statements(sql_text: str) -> list[str]:
    """Strip single-line SQL comments and split script into executable statements."""
    cleaned_lines: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        cleaned_lines.append(line)
    joined = "\n".join(cleaned_lines)
    return [stmt.strip() for stmt in joined.split(";") if stmt.strip()]


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine for PostgreSQL or SQLite."""
    resolved_url = get_database_url(database_url)
    url = make_url(resolved_url)

    if url.get_backend_name() == "sqlite":
        db_file = url.database
        if db_file and db_file != ":memory:":
            Path(db_file).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(resolved_url, future=True)

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    return create_engine(resolved_url, future=True, pool_pre_ping=True)


def init_bi_views(engine: Engine, views_path: Path = SQL_BI_VIEWS_PATH) -> None:
    """Create portable BI semantic layer views idempotently."""
    sql_text = views_path.read_text(encoding="utf-8")
    statements = _split_sql_statements(sql_text)
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


def init_schema(
    engine: Engine,
    schema_path: Path = SQL_SCHEMA_PATH,
    include_views: bool = True,
) -> None:
    """Execute ANSI SQL schema script (and optional BI views) idempotently."""
    sql_text = schema_path.read_text(encoding="utf-8")
    statements = _split_sql_statements(sql_text)
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))
    if include_views and SQL_BI_VIEWS_PATH.exists():
        init_bi_views(engine)


def replace_portfolio_exposures(engine: Engine, df: pd.DataFrame) -> int:
    """Idempotently replace portfolio_exposures rows for the reporting dates present in df."""
    if df.empty:
        return 0

    ordered_columns = [
        "reporting_date",
        "exposure_id",
        "obligor_id",
        "segment",
        "sector",
        "region",
        "internal_rating",
        "ead",
        "pd",
        "lgd",
        "expected_loss",
        "days_past_due",
        "ifrs9_stage",
        "collateral_value",
        "ltv_ratio",
        "interest_rate",
        "is_default",
        "etl_run_id",
    ]
    payload = df[ordered_columns].copy()
    payload["reporting_date"] = payload["reporting_date"].astype(str)

    records: list[dict[str, Any]] = []
    for raw_row in payload.to_dict(orient="records"):
        row = {
            str(k): (None if pd.isna(v) else v)
            for k, v in raw_row.items()
        }
        records.append(row)

    reporting_dates = sorted({str(d) for d in payload["reporting_date"].unique()})
    insert_sql = text(
        """
        INSERT INTO portfolio_exposures (
            reporting_date, exposure_id, obligor_id, segment, sector, region,
            internal_rating, ead, pd, lgd, expected_loss, days_past_due,
            ifrs9_stage, collateral_value, ltv_ratio, interest_rate, is_default,
            etl_run_id
        ) VALUES (
            :reporting_date, :exposure_id, :obligor_id, :segment, :sector, :region,
            :internal_rating, :ead, :pd, :lgd, :expected_loss, :days_past_due,
            :ifrs9_stage, :collateral_value, :ltv_ratio, :interest_rate, :is_default,
            :etl_run_id
        )
        """
    )

    with engine.begin() as conn:
        for rdate in reporting_dates:
            conn.execute(
                text("DELETE FROM portfolio_exposures WHERE reporting_date = :rdate"),
                {"rdate": rdate},
            )
        conn.execute(insert_sql, records)

    return len(records)


def save_quality_run(
    engine: Engine,
    summary: dict[str, Any],
    issues: list[dict[str, Any]],
) -> None:
    """Persist data quality run summary and detected issues."""
    run_sql = text(
        """
        INSERT INTO data_quality_runs (
            run_id, run_timestamp, source_file, total_rows, valid_rows,
            quarantined_rows, missing_value_count, outlier_count,
            schema_violation_count, consistency_violation_count,
            quality_score, status
        ) VALUES (
            :run_id, :run_timestamp, :source_file, :total_rows, :valid_rows,
            :quarantined_rows, :missing_value_count, :outlier_count,
            :schema_violation_count, :consistency_violation_count,
            :quality_score, :status
        )
        """
    )
    issue_sql = text(
        """
        INSERT INTO data_quality_issues (
            issue_id, run_id, check_type, severity, column_name,
            affected_rows, description
        ) VALUES (
            :issue_id, :run_id, :check_type, :severity, :column_name,
            :affected_rows, :description
        )
        """
    )
    with engine.begin() as conn:
        conn.execute(run_sql, summary)
        if issues:
            conn.execute(issue_sql, issues)


def load_named_sql_queries(sql_path: Path) -> dict[str, str]:
    """Parse `-- name: <query_name>` blocks from a portable SQL file."""
    queries: dict[str, str] = {}
    current_name: str | None = None
    buffer: list[str] = []

    for raw_line in sql_path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("-- name:"):
            if current_name is not None:
                sql_body = "\n".join(buffer).strip().rstrip(";").strip()
                if sql_body:
                    queries[current_name] = sql_body
            current_name = stripped.split(":", 1)[1].strip()
            buffer = []
            continue
        if stripped.startswith("--"):
            continue
        if current_name is not None:
            buffer.append(raw_line)

    if current_name is not None:
        sql_body = "\n".join(buffer).strip().rstrip(";").strip()
        if sql_body:
            queries[current_name] = sql_body

    return queries


def query_dataframe(
    engine: Engine,
    sql: str,
    params: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Execute a SELECT statement and return the result as a pandas DataFrame."""
    with engine.connect() as conn:
        result = conn.execute(text(sql), params or {})
        rows = result.fetchall()
        columns = list(result.keys())
    return pd.DataFrame(rows, columns=columns)


def replace_kri_history(
    engine: Engine,
    records: list[dict[str, Any]],
    reporting_dates: list[str],
) -> int:
    """Idempotently replace kri_history rows for the given reporting dates."""
    if not records:
        return 0
    insert_sql = text(
        """
        INSERT INTO kri_history (
            kri_record_id, reporting_date, kri_code, kri_name, kri_value,
            unit, green_threshold, amber_threshold, red_threshold,
            direction, alert_status, calculated_at
        ) VALUES (
            :kri_record_id, :reporting_date, :kri_code, :kri_name, :kri_value,
            :unit, :green_threshold, :amber_threshold, :red_threshold,
            :direction, :alert_status, :calculated_at
        )
        """
    )
    with engine.begin() as conn:
        for rdate in sorted(set(reporting_dates)):
            conn.execute(
                text("DELETE FROM kri_history WHERE reporting_date = :rdate"),
                {"rdate": rdate},
            )
        conn.execute(insert_sql, records)
    return len(records)


def replace_stress_test_results(
    engine: Engine,
    records: list[dict[str, Any]],
    reporting_dates: list[str],
) -> int:
    """Idempotently replace stress_test_results rows for the given reporting dates."""
    if not records:
        return 0
    insert_sql = text(
        """
        INSERT INTO stress_test_results (
            result_id, run_id, reporting_date, scenario_name, segment,
            total_ead, stressed_pd_avg, stressed_lgd_avg, expected_loss,
            unexpected_loss, el_rate, capital_impact_ratio, calculated_at
        ) VALUES (
            :result_id, :run_id, :reporting_date, :scenario_name, :segment,
            :total_ead, :stressed_pd_avg, :stressed_lgd_avg, :expected_loss,
            :unexpected_loss, :el_rate, :capital_impact_ratio, :calculated_at
        )
        """
    )
    with engine.begin() as conn:
        for rdate in sorted(set(reporting_dates)):
            conn.execute(
                text("DELETE FROM stress_test_results WHERE reporting_date = :rdate"),
                {"rdate": rdate},
            )
        conn.execute(insert_sql, records)
    return len(records)
