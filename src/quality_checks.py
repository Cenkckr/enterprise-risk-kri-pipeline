"""Data quality validation engine for enterprise credit risk portfolios."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    INTEGER_COLUMNS,
    NUMERIC_COLUMNS,
    QUALITY_PASS_THRESHOLD,
    QUALITY_WARN_THRESHOLD,
    REQUIRED_COLUMNS,
    VALID_RATINGS,
    VALID_SEGMENTS,
)


@dataclass(frozen=True)
class QualityIssue:
    """Single aggregated data quality finding."""

    issue_id: str
    run_id: str
    check_type: str
    severity: str
    column_name: str
    affected_rows: int
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "run_id": self.run_id,
            "check_type": self.check_type,
            "severity": self.severity,
            "column_name": self.column_name,
            "affected_rows": int(self.affected_rows),
            "description": self.description,
        }


@dataclass
class QualityReport:
    """Full outcome of running quality checks on a raw portfolio DataFrame."""

    run_id: str
    run_timestamp: str
    source_file: str
    total_rows: int
    valid_rows: int
    quarantined_rows: int
    missing_value_count: int
    outlier_count: int
    schema_violation_count: int
    consistency_violation_count: int
    quality_score: float
    status: str
    issues: list[QualityIssue]
    clean_df: pd.DataFrame
    quarantine_df: pd.DataFrame

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "run_timestamp": self.run_timestamp,
            "source_file": self.source_file,
            "total_rows": int(self.total_rows),
            "valid_rows": int(self.valid_rows),
            "quarantined_rows": int(self.quarantined_rows),
            "missing_value_count": int(self.missing_value_count),
            "outlier_count": int(self.outlier_count),
            "schema_violation_count": int(self.schema_violation_count),
            "consistency_violation_count": int(self.consistency_violation_count),
            "quality_score": float(self.quality_score),
            "status": self.status,
        }

    def to_markdown(self) -> str:
        lines = [
            "# Faz 1 — Veri Kalite Raporu",
            "",
            f"- **Çalışma Kimliği (`run_id`):** `{self.run_id}`",
            f"- **Zaman Damgası (UTC):** `{self.run_timestamp}`",
            f"- **Kaynak Dosya:** `{self.source_file}`",
            f"- **Durum:** **{self.status}**",
            f"- **Kalite Skoru:** **{self.quality_score:.2f} / 100.00**",
            "",
            "## Özet Metrikler",
            "",
            "| Metrik | Değer |",
            "| --- | ---: |",
            f"| Toplam Ham Satır | {self.total_rows} |",
            f"| Geçerli (Temiz) Satır | {self.valid_rows} |",
            f"| Karantinaya Alınan Satır | {self.quarantined_rows} |",
            f"| Eksik Değer Sayısı | {self.missing_value_count} |",
            f"| Aykırı / Sınır Dışı Değer Sayısı | {self.outlier_count} |",
            f"| Şema İhlali Sayısı | {self.schema_violation_count} |",
            f"| Tutarlılık İhlali Sayısı | {self.consistency_violation_count} |",
            "",
            "## Tespit Edilen Bulgular",
            "",
        ]
        if not self.issues:
            lines.append("Hiçbir veri kalite sorunu tespit edilmedi.")
        else:
            lines.extend(
                [
                    "| Kontrol Tipi | Önem | Kolon | Etkilenen Satır | Açıklama |",
                    "| --- | --- | --- | ---: | --- |",
                ]
            )
            for issue in self.issues:
                lines.append(
                    f"| `{issue.check_type}` | `{issue.severity}` | `{issue.column_name}` | "
                    f"{issue.affected_rows} | {issue.description} |"
                )
        lines.append("")
        return "\n".join(lines)


def _is_missing_series(series: pd.Series[Any]) -> pd.Series[bool]:
    is_na = series.isna()
    is_blank = series.astype(str).str.strip().isin({"", "nan", "NaN", "None", "NULL"})
    return (is_na | is_blank).astype(bool)


def _compute_quality_score(
    total_rows: int,
    valid_rows: int,
    warn_issue_count: int,
    has_fatal_schema_error: bool,
) -> float:
    if has_fatal_schema_error or total_rows == 0:
        return 0.0
    base_pct = (valid_rows / total_rows) * 100.0
    warn_penalty = min(10.0, warn_issue_count * 0.5)
    return round(float(max(0.0, min(100.0, base_pct - warn_penalty))), 2)


def _determine_status(quality_score: float, has_fatal_schema_error: bool) -> str:
    if has_fatal_schema_error or quality_score < QUALITY_WARN_THRESHOLD:
        return "FAIL"
    if quality_score < QUALITY_PASS_THRESHOLD:
        return "WARN"
    return "PASS"


def run_quality_checks(
    raw_df: pd.DataFrame,
    run_id: str,
    source_file: str,
) -> QualityReport:
    """Validate schema, types, missing values, duplicates, outliers, and IFRS 9 consistency."""
    run_timestamp = datetime.now(UTC).isoformat(timespec="seconds")
    total_rows = int(len(raw_df))
    issues: list[QualityIssue] = []
    issue_seq = 0

    def add_issue(
        check_type: str,
        severity: str,
        column_name: str,
        affected_rows: int,
        description: str,
    ) -> None:
        nonlocal issue_seq
        issue_seq += 1
        issues.append(
            QualityIssue(
                issue_id=f"{run_id}-ISS-{issue_seq:03d}",
                run_id=run_id,
                check_type=check_type,
                severity=severity,
                column_name=column_name,
                affected_rows=int(affected_rows),
                description=description,
            )
        )

    # 1. Schema checks
    present_cols = set(raw_df.columns)
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in present_cols]
    extra_cols = sorted(present_cols - set(REQUIRED_COLUMNS))
    schema_violation_count = len(missing_cols)

    if extra_cols:
        add_issue(
            "SCHEMA",
            "INFO",
            ", ".join(extra_cols),
            total_rows,
            f"Beklenmeyen ek kolon(lar) yoksayıldı: {', '.join(extra_cols)}",
        )

    if missing_cols:
        add_issue(
            "SCHEMA",
            "ERROR",
            ", ".join(missing_cols),
            total_rows,
            f"Zorunlu kolon(lar) eksik: {', '.join(missing_cols)}",
        )
        return QualityReport(
            run_id=run_id,
            run_timestamp=run_timestamp,
            source_file=source_file,
            total_rows=total_rows,
            valid_rows=0,
            quarantined_rows=total_rows,
            missing_value_count=0,
            outlier_count=0,
            schema_violation_count=schema_violation_count,
            consistency_violation_count=0,
            quality_score=0.0,
            status="FAIL",
            issues=issues,
            clean_df=pd.DataFrame(),
            quarantine_df=raw_df.copy(),
        )

    df = raw_df[list(REQUIRED_COLUMNS)].copy()
    quarantine_reasons: list[list[str]] = [[] for _ in range(total_rows)]

    def flag_rows(mask: pd.Series[bool], reason: str) -> int:
        positions = np.flatnonzero(mask.to_numpy(dtype=bool, na_value=False))
        for pos in positions:
            quarantine_reasons[int(pos)].append(reason)
        return int(len(positions))

    # 2. Missing value checks
    missing_value_count = 0
    for col in REQUIRED_COLUMNS:
        miss_mask = _is_missing_series(df[col])
        count = flag_rows(miss_mask, f"missing:{col}")
        if count > 0:
            missing_value_count += count
            add_issue(
                "MISSING",
                "ERROR",
                col,
                count,
                f"'{col}' kolonunda {count} adet eksik/boş değer bulundu.",
            )

    # 3. Type checks
    parsed_dates = pd.to_datetime(df["reporting_date"], errors="coerce", format="mixed")
    bad_date_mask = (~_is_missing_series(df["reporting_date"])) & parsed_dates.isna()
    bad_date_count = flag_rows(bad_date_mask, "type:reporting_date")
    if bad_date_count > 0:
        add_issue(
            "TYPE",
            "ERROR",
            "reporting_date",
            bad_date_count,
            f"'reporting_date' kolonunda {bad_date_count} geçersiz tarih formatı bulundu.",
        )

    numeric_parsed: dict[str, pd.Series[float]] = {}
    for col in NUMERIC_COLUMNS:
        not_missing = ~_is_missing_series(df[col])
        coerced = pd.to_numeric(df[col], errors="coerce")
        bad_num_mask = not_missing & coerced.isna()
        bad_num_count = flag_rows(bad_num_mask, f"type:{col}")
        if bad_num_count > 0:
            add_issue(
                "TYPE",
                "ERROR",
                col,
                bad_num_count,
                f"'{col}' kolonunda {bad_num_count} sayısal olmayan değer bulundu.",
            )
        numeric_parsed[col] = coerced

    for col in INTEGER_COLUMNS:
        coerced = numeric_parsed[col]
        non_int_mask = coerced.notna() & ((coerced % 1) != 0)
        non_int_count = flag_rows(non_int_mask, f"type_int:{col}")
        if non_int_count > 0:
            add_issue(
                "TYPE",
                "ERROR",
                col,
                non_int_count,
                f"'{col}' kolonunda {non_int_count} tam sayı olmayan değer bulundu.",
            )

    # Normalize working columns for downstream domain & consistency checks
    norm_df = pd.DataFrame(index=df.index)
    norm_df["reporting_date"] = parsed_dates.dt.strftime("%Y-%m-%d")
    for col in ("exposure_id", "obligor_id", "segment", "sector", "region", "internal_rating"):
        norm_df[col] = df[col].astype(str).str.strip()
    for col in NUMERIC_COLUMNS:
        norm_df[col] = numeric_parsed[col]

    # 4. Duplicate primary key checks (reporting_date, exposure_id)
    dup_mask = (
        norm_df["reporting_date"].notna()
        & (~_is_missing_series(df["exposure_id"]))
        & norm_df.duplicated(subset=["reporting_date", "exposure_id"], keep="first")
    )
    dup_count = flag_rows(dup_mask, "duplicate:pk")
    if dup_count > 0:
        add_issue(
            "DUPLICATE",
            "ERROR",
            "reporting_date, exposure_id",
            dup_count,
            f"Mükerrer birincil anahtar içeren {dup_count} satır karantinaya alındı.",
        )

    # 5. Domain / range outlier checks (ERROR -> quarantine)
    outlier_count = 0
    domain_rules: list[tuple[str, pd.Series[bool], str]] = [
        ("ead", norm_df["ead"].notna() & (norm_df["ead"] <= 0), "EAD <= 0"),
        (
            "pd",
            norm_df["pd"].notna() & ((norm_df["pd"] < 0.0) | (norm_df["pd"] > 1.0)),
            "PD [0, 1] aralığı dışında",
        ),
        (
            "lgd",
            norm_df["lgd"].notna() & ((norm_df["lgd"] < 0.0) | (norm_df["lgd"] > 1.0)),
            "LGD [0, 1] aralığı dışında",
        ),
        (
            "days_past_due",
            norm_df["days_past_due"].notna() & (norm_df["days_past_due"] < 0),
            "days_past_due < 0",
        ),
        (
            "ifrs9_stage",
            norm_df["ifrs9_stage"].notna() & (~norm_df["ifrs9_stage"].isin([1, 2, 3])),
            "ifrs9_stage {1, 2, 3} dışında",
        ),
        (
            "collateral_value",
            norm_df["collateral_value"].notna() & (norm_df["collateral_value"] < 0),
            "collateral_value < 0",
        ),
        (
            "interest_rate",
            norm_df["interest_rate"].notna()
            & ((norm_df["interest_rate"] < 0.0) | (norm_df["interest_rate"] > 1.0)),
            "interest_rate [0, 1] aralığı dışında",
        ),
        (
            "is_default",
            norm_df["is_default"].notna() & (~norm_df["is_default"].isin([0, 1])),
            "is_default {0, 1} dışında",
        ),
        (
            "segment",
            (~_is_missing_series(df["segment"])) & (~norm_df["segment"].isin(VALID_SEGMENTS)),
            "Geçersiz segment kodu",
        ),
        (
            "internal_rating",
            (~_is_missing_series(df["internal_rating"]))
            & (~norm_df["internal_rating"].isin(VALID_RATINGS)),
            "Geçersiz internal_rating kodu",
        ),
    ]
    for col, mask, label in domain_rules:
        cnt = flag_rows(mask, f"domain:{col}")
        if cnt > 0:
            outlier_count += cnt
            add_issue(
                "OUTLIER",
                "ERROR",
                col,
                cnt,
                f"'{col}' kolonunda {cnt} alan sınırı ihlali tespit edildi ({label}).",
            )

    # 6. Cross-field Basel / IFRS 9 consistency checks
    consistency_violation_count = 0
    dpd90_mask = (
        norm_df["days_past_due"].notna()
        & norm_df["ifrs9_stage"].notna()
        & norm_df["is_default"].notna()
        & (norm_df["days_past_due"] >= 90)
        & ((norm_df["ifrs9_stage"] != 3) | (norm_df["is_default"] != 1))
    )
    dpd90_count = flag_rows(dpd90_mask, "consistency:dpd90_stage3")
    if dpd90_count > 0:
        consistency_violation_count += dpd90_count
        add_issue(
            "CONSISTENCY",
            "ERROR",
            "days_past_due, ifrs9_stage, is_default",
            dpd90_count,
            f"DPD >= 90 olup Stage 3 veya temerrüt (is_default=1) olmayan {dpd90_count} satır.",
        )

    rating_d_mask = (
        (norm_df["internal_rating"] == "D")
        & norm_df["ifrs9_stage"].notna()
        & norm_df["is_default"].notna()
        & ((norm_df["ifrs9_stage"] != 3) | (norm_df["is_default"] != 1))
    )
    rating_d_count = flag_rows(rating_d_mask, "consistency:rating_d_default")
    if rating_d_count > 0:
        consistency_violation_count += rating_d_count
        add_issue(
            "CONSISTENCY",
            "ERROR",
            "internal_rating, ifrs9_stage, is_default",
            rating_d_count,
            f"Rating 'D' olup Stage 3 / is_default=1 olmayan {rating_d_count} satır.",
        )

    # Partition clean vs quarantine rows
    is_quarantined = pd.Series([len(r) > 0 for r in quarantine_reasons], index=df.index)
    quarantine_df = raw_df.loc[is_quarantined].copy()
    if not quarantine_df.empty:
        quarantine_df["quarantine_reasons"] = [
            ";".join(r) for r in quarantine_reasons if r
        ]

    clean_df = norm_df.loc[~is_quarantined].copy()

    # Early warning consistency check (30 <= DPD < 90 and Stage < 2 -> WARN, retained)
    warn_issue_count = 0
    if not clean_df.empty:
        dpd30_warn_mask = (
            (clean_df["days_past_due"] >= 30)
            & (clean_df["days_past_due"] < 90)
            & (clean_df["ifrs9_stage"] < 2)
        )
        dpd30_warn_count = int(dpd30_warn_mask.sum())
        if dpd30_warn_count > 0:
            consistency_violation_count += dpd30_warn_count
            warn_issue_count += dpd30_warn_count
            add_issue(
                "CONSISTENCY",
                "WARN",
                "days_past_due, ifrs9_stage",
                dpd30_warn_count,
                f"30 <= DPD < 90 olup Stage < 2 olan {dpd30_warn_count} satır (izleme uyarısı).",
            )

        # Statistical extreme IQR outlier check on clean rows (WARN, retained)
        for col in ("ead", "interest_rate"):
            q1 = float(clean_df[col].quantile(0.25))
            q3 = float(clean_df[col].quantile(0.75))
            iqr = q3 - q1
            if iqr > 0:
                upper_fence = q3 + 3.0 * iqr
                iqr_count = int((clean_df[col] > upper_fence).sum())
                if iqr_count > 0:
                    outlier_count += iqr_count
                    warn_issue_count += 1
                    add_issue(
                        "OUTLIER",
                        "WARN",
                        col,
                        iqr_count,
                        f"'{col}' için istatistiksel üst çit ({upper_fence:,.4f}) üzerinde "
                        f"{iqr_count} aykırı değer tespit edildi (karantinaya alınmadı).",
                    )

        # Enforce final clean dtypes and compute derived risk columns
        for col in INTEGER_COLUMNS:
            clean_df[col] = clean_df[col].astype(int)
        for col in ("ead", "pd", "lgd", "collateral_value", "interest_rate"):
            clean_df[col] = clean_df[col].astype(float)

        clean_df["expected_loss"] = (clean_df["ead"] * clean_df["pd"] * clean_df["lgd"]).round(4)
        clean_df["ltv_ratio"] = np.where(
            clean_df["collateral_value"] > 0,
            (clean_df["ead"] / clean_df["collateral_value"]).round(6),
            np.nan,
        )
        clean_df["etl_run_id"] = run_id

    valid_rows = int(len(clean_df))
    quarantined_rows = int(len(quarantine_df))
    quality_score = _compute_quality_score(
        total_rows=total_rows,
        valid_rows=valid_rows,
        warn_issue_count=warn_issue_count,
        has_fatal_schema_error=False,
    )
    status = _determine_status(quality_score=quality_score, has_fatal_schema_error=False)

    return QualityReport(
        run_id=run_id,
        run_timestamp=run_timestamp,
        source_file=source_file,
        total_rows=total_rows,
        valid_rows=valid_rows,
        quarantined_rows=quarantined_rows,
        missing_value_count=missing_value_count,
        outlier_count=outlier_count,
        schema_violation_count=schema_violation_count,
        consistency_violation_count=consistency_violation_count,
        quality_score=quality_score,
        status=status,
        issues=issues,
        clean_df=clean_df,
        quarantine_df=quarantine_df,
    )
