"""Project configuration, constants, and environment helpers."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
SQL_SCHEMA_PATH: Path = PROJECT_ROOT / "sql" / "schema.sql"
DEFAULT_DB_URL: str = "sqlite:///data/risk_pipeline.db"
DEFAULT_RAW_CSV: Path = PROJECT_ROOT / "data" / "raw_portfolio.csv"
DEFAULT_QUARANTINE_CSV: Path = PROJECT_ROOT / "data" / "quarantined_rows.csv"
DEFAULT_DQ_REPORT_PATH: Path = PROJECT_ROOT / "reports" / "phase1_data_quality_report.md"

REPORTING_DATES: tuple[str, ...] = (
    "2025-03-31",
    "2025-06-30",
    "2025-09-30",
    "2025-12-31",
    "2026-03-31",
    "2026-06-30",
)

REQUIRED_COLUMNS: tuple[str, ...] = (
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
    "days_past_due",
    "ifrs9_stage",
    "collateral_value",
    "interest_rate",
    "is_default",
)

NUMERIC_COLUMNS: tuple[str, ...] = (
    "ead",
    "pd",
    "lgd",
    "days_past_due",
    "ifrs9_stage",
    "collateral_value",
    "interest_rate",
    "is_default",
)

INTEGER_COLUMNS: tuple[str, ...] = (
    "days_past_due",
    "ifrs9_stage",
    "is_default",
)

VALID_SEGMENTS: tuple[str, ...] = (
    "Corporate",
    "SME",
    "Retail_Mortgage",
    "Consumer",
    "Financial_Institutions",
)

VALID_RATINGS: tuple[str, ...] = (
    "AAA",
    "AA",
    "A",
    "BBB",
    "BB",
    "B",
    "CCC",
    "D",
)

VALID_SECTORS: tuple[str, ...] = (
    "Manufacturing",
    "Energy",
    "Real_Estate",
    "Technology",
    "Healthcare",
    "Retail_Trade",
    "Logistics",
    "Financials",
    "Agriculture",
)

VALID_REGIONS: tuple[str, ...] = (
    "Marmara",
    "Central_Anatolia",
    "Aegean",
    "Mediterranean",
    "Black_Sea",
    "Eastern",
)

QUALITY_PASS_THRESHOLD: float = 95.0
QUALITY_WARN_THRESHOLD: float = 85.0


def get_database_url(explicit_url: str | None = None) -> str:
    """Resolve DATABASE_URL from argument, environment/.env, or default SQLite path."""
    load_dotenv(PROJECT_ROOT / ".env")
    raw_url = explicit_url or os.getenv("DATABASE_URL") or DEFAULT_DB_URL

    if raw_url.startswith("sqlite:///") and not raw_url.startswith("sqlite:////"):
        rel_path = raw_url.removeprefix("sqlite:///")
        if rel_path == ":memory:":
            return raw_url
        candidate = Path(rel_path)
        if not candidate.is_absolute():
            resolved = (PROJECT_ROOT / candidate).resolve()
            return f"sqlite:///{resolved.as_posix()}"
    return raw_url


def get_data_seed(explicit_seed: int | None = None) -> int:
    """Resolve deterministic seed from argument or environment."""
    if explicit_seed is not None:
        return explicit_seed
    load_dotenv(PROJECT_ROOT / ".env")
    return int(os.getenv("DATA_SEED", "42"))
