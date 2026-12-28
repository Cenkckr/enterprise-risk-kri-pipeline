"""Project configuration, constants, and environment helpers."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
SQL_SCHEMA_PATH: Path = PROJECT_ROOT / "sql" / "schema.sql"
SQL_KRI_QUERIES_PATH: Path = PROJECT_ROOT / "sql" / "kri_queries.sql"
SQL_BI_VIEWS_PATH: Path = PROJECT_ROOT / "sql" / "bi_views.sql"
DEFAULT_DB_URL: str = "sqlite:///data/risk_pipeline.db"
DEFAULT_RAW_CSV: Path = PROJECT_ROOT / "data" / "raw_portfolio.csv"
DEFAULT_QUARANTINE_CSV: Path = PROJECT_ROOT / "data" / "quarantined_rows.csv"
DEFAULT_DQ_REPORT_PATH: Path = PROJECT_ROOT / "reports" / "phase1_data_quality_report.md"
DEFAULT_PHASE2_REPORT_PATH: Path = PROJECT_ROOT / "reports" / "phase2_kri_stress_report.md"
DEFAULT_EXEC_REPORT_DIR: Path = PROJECT_ROOT / "reports"
DEFAULT_MODEL_VAL_REPORT_PATH: Path = PROJECT_ROOT / "reports" / "model_validation_report.md"
DEFAULT_ALERT_PAYLOAD_PATH: Path = PROJECT_ROOT / "reports" / "kri_alerts_payload.json"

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


@dataclass(frozen=True)
class KRIDefinition:
    """Threshold and direction metadata for a single Key Risk Indicator."""

    code: str
    name: str
    unit: str
    green_threshold: float
    amber_threshold: float
    red_threshold: float
    direction: str


KRI_DEFINITIONS: tuple[KRIDefinition, ...] = (
    KRIDefinition(
        code="KRI_NPL_RATIO",
        name="NPL / Temerrüt Oranı (EAD %)",
        unit="pct",
        green_threshold=3.0,
        amber_threshold=3.0,
        red_threshold=5.0,
        direction="HIGHER_IS_WORSE",
    ),
    KRIDefinition(
        code="KRI_EL_RATE",
        name="Beklenen Kayıp Oranı (EL / EAD %)",
        unit="pct",
        green_threshold=2.5,
        amber_threshold=2.5,
        red_threshold=4.0,
        direction="HIGHER_IS_WORSE",
    ),
    KRIDefinition(
        code="KRI_STAGE2_SHARE",
        name="IFRS 9 Stage 2 Payı (EAD %)",
        unit="pct",
        green_threshold=8.0,
        amber_threshold=8.0,
        red_threshold=12.0,
        direction="HIGHER_IS_WORSE",
    ),
    KRIDefinition(
        code="KRI_HIGH_RISK_SHARE",
        name="Yüksek Riskli Derece Payı (B/CCC/D %)",
        unit="pct",
        green_threshold=18.0,
        amber_threshold=18.0,
        red_threshold=25.0,
        direction="HIGHER_IS_WORSE",
    ),
    KRIDefinition(
        code="KRI_TOP10_CONC",
        name="İlk 10 Müşteri Yoğunlaşması (EAD %)",
        unit="pct",
        green_threshold=40.0,
        amber_threshold=40.0,
        red_threshold=50.0,
        direction="HIGHER_IS_WORSE",
    ),
    KRIDefinition(
        code="KRI_COLLATERAL_COV",
        name="Teminat Karşılama Oranı (%)",
        unit="pct",
        green_threshold=90.0,
        amber_threshold=88.0,
        red_threshold=88.0,
        direction="LOWER_IS_WORSE",
    ),
    KRIDefinition(
        code="KRI_DQ_SCORE",
        name="Veri Kalitesi Skoru",
        unit="score",
        green_threshold=95.0,
        amber_threshold=85.0,
        red_threshold=85.0,
        direction="LOWER_IS_WORSE",
    ),
)

KRI_SOURCE_COLUMN_MAP: dict[str, str] = {
    "KRI_NPL_RATIO": "npl_ratio_pct",
    "KRI_EL_RATE": "el_rate_pct",
    "KRI_STAGE2_SHARE": "stage2_share_pct",
    "KRI_HIGH_RISK_SHARE": "high_risk_share_pct",
    "KRI_TOP10_CONC": "top10_concentration_pct",
    "KRI_COLLATERAL_COV": "collateral_coverage_pct",
}


@dataclass(frozen=True)
class StressScenario:
    """Macro-economic credit stress scenario shock parameters."""

    name: str
    pd_multiplier: float
    lgd_add_on: float
    collateral_haircut: float
    ead_ccf_shock: float
    description: str


STRESS_SCENARIOS: tuple[StressScenario, ...] = (
    StressScenario(
        name="Baseline",
        pd_multiplier=1.00,
        lgd_add_on=0.00,
        collateral_haircut=0.00,
        ead_ccf_shock=1.00,
        description="Baz makro görünüm (mevcut portföy PD/LGD/EAD parametreleri).",
    ),
    StressScenario(
        name="Adverse",
        pd_multiplier=1.65,
        lgd_add_on=0.08,
        collateral_haircut=0.15,
        ead_ccf_shock=1.05,
        description="Olumsuz makro senaryo (büyüme yavaşlaması ve teminat değer kaybı).",
    ),
    StressScenario(
        name="Severely_Adverse",
        pd_multiplier=2.60,
        lgd_add_on=0.18,
        collateral_haircut=0.30,
        ead_ccf_shock=1.12,
        description="Aşırı olumsuz senaryo (derin resesyon ve yüksek temerrüt sıçraması).",
    ),
)

SEGMENT_PD_BETA: dict[str, float] = {
    "Corporate": 1.05,
    "SME": 1.20,
    "Retail_Mortgage": 0.95,
    "Consumer": 1.15,
    "Financial_Institutions": 0.85,
}

SEGMENT_ASSET_CORRELATION: dict[str, float] = {
    "Corporate": 0.20,
    "SME": 0.12,
    "Retail_Mortgage": 0.15,
    "Consumer": 0.04,
    "Financial_Institutions": 0.24,
}

VASICEK_CONFIDENCE_LEVEL: float = 0.999
BASELINE_CAPITAL_RATIO: float = 0.12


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
