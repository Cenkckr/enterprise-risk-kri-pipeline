"""Adapter mapping LendingClub-format loan CSVs into the canonical 15-column schema."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import REQUIRED_COLUMNS

_GRADE_TO_RATING: dict[str, str] = {
    "A": "AA",
    "B": "A",
    "C": "BBB",
    "D": "BB",
    "E": "B",
    "F": "CCC",
    "G": "CCC",
}

_GRADE_BASE_PD: dict[str, float] = {
    "A": 0.0025,
    "B": 0.0070,
    "C": 0.0180,
    "D": 0.0420,
    "E": 0.0850,
    "F": 0.1650,
    "G": 0.2400,
}

_STATE_TO_REGION: dict[str, str] = {
    "NY": "Marmara",
    "NJ": "Marmara",
    "MA": "Marmara",
    "CA": "Aegean",
    "OR": "Aegean",
    "WA": "Aegean",
    "TX": "Central_Anatolia",
    "IL": "Central_Anatolia",
    "CO": "Central_Anatolia",
    "FL": "Mediterranean",
    "GA": "Mediterranean",
    "AZ": "Mediterranean",
    "OH": "Black_Sea",
    "MI": "Black_Sea",
}

_PURPOSE_TO_SECTOR: dict[str, str] = {
    "small_business": "Retail_Trade",
    "debt_consolidation": "Financials",
    "credit_card": "Financials",
    "home_improvement": "Real_Estate",
    "house": "Real_Estate",
    "car": "Logistics",
    "medical": "Healthcare",
    "renewable_energy": "Energy",
    "major_purchase": "Manufacturing",
}


def _parse_rate(value: Any) -> float:
    text = str(value).strip().rstrip("%")
    num = float(text)
    return round(num / 100.0 if num > 1.0 else num, 6)


def _map_status(loan_status: str, grade: str) -> tuple[int, int, int, str, float]:
    norm = loan_status.strip().lower()
    rating = _GRADE_TO_RATING.get(grade, "BBB")
    base_pd = _GRADE_BASE_PD.get(grade, 0.025)

    if norm in {"charged off", "default"}:
        return 120, 3, 1, "D", 1.0
    if "late (31-120" in norm:
        return 60, 2, 0, rating, min(1.0, base_pd * 1.8)
    if "late (16-30" in norm or norm == "in grace period":
        return 20, 2, 0, rating, min(1.0, base_pd * 1.3)
    return 0, 1, 0, rating, base_pd


def map_lending_club_dataframe(
    raw_df: pd.DataFrame,
    reporting_date: str = "2026-06-30",
) -> pd.DataFrame:
    """Convert LendingClub-like records into the canonical 15-column pipeline schema."""
    rows: list[dict[str, Any]] = []
    for idx, row in raw_df.iterrows():
        grade = str(row.get("grade", "C")).strip().upper()[:1]
        purpose = str(row.get("purpose", "debt_consolidation")).strip().lower()
        home_own = str(row.get("home_ownership", "RENT")).strip().upper()
        state = str(row.get("addr_state", "NY")).strip().upper()
        ead = float(row["loan_amnt"])
        interest_rate = _parse_rate(row["int_rate"])

        if purpose == "small_business":
            segment = "SME"
            lgd = 0.48
            coll = round(ead * 0.55, 2)
        elif home_own == "MORTGAGE" and purpose in {"house", "home_improvement"}:
            segment = "Retail_Mortgage"
            lgd = 0.25
            coll = round(ead * 1.25, 2)
        else:
            segment = "Consumer"
            lgd = 0.62
            coll = 0.0

        dpd, stage, is_default, rating, pd_val = _map_status(
            str(row.get("loan_status", "Current")),
            grade,
        )

        raw_id = str(row.get("id", f"LC-{idx}"))
        raw_member = str(row.get("member_id", f"MEM-{idx}"))
        rows.append(
            {
                "reporting_date": reporting_date,
                "exposure_id": f"LC-{raw_id}",
                "obligor_id": f"LCM-{raw_member}",
                "segment": segment,
                "sector": _PURPOSE_TO_SECTOR.get(purpose, "Retail_Trade"),
                "region": _STATE_TO_REGION.get(state, "Eastern"),
                "internal_rating": rating,
                "ead": round(ead, 2),
                "pd": round(pd_val, 6),
                "lgd": round(lgd, 6),
                "days_past_due": dpd,
                "ifrs9_stage": stage,
                "collateral_value": coll,
                "interest_rate": interest_rate,
                "is_default": is_default,
            }
        )

    return pd.DataFrame(rows, columns=list(REQUIRED_COLUMNS))


def convert_lending_club_csv(
    input_csv: Path,
    output_csv: Path,
    reporting_date: str = "2026-06-30",
) -> dict[str, Any]:
    """Read a LendingClub CSV file, map to canonical schema, and write output CSV."""
    raw_df = pd.read_csv(input_csv)
    mapped_df = map_lending_club_dataframe(raw_df, reporting_date=reporting_date)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    mapped_df.to_csv(output_csv, index=False)
    return {
        "input_csv": str(input_csv),
        "output_csv": str(output_csv),
        "rows_converted": int(len(mapped_df)),
        "reporting_date": reporting_date,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert a LendingClub-format CSV to the canonical risk pipeline schema."
    )
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reporting-date", type=str, default="2026-06-30")
    args = parser.parse_args()

    out = convert_lending_club_csv(args.input, args.output, reporting_date=args.reporting_date)
    print(f"Converted {out['rows_converted']} rows -> {out['output_csv']}")


if __name__ == "__main__":
    main()
