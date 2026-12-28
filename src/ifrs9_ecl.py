"""IFRS 9 multi-year Lifetime ECL and Stage 1 -> Stage 2 cliff effect analysis."""

from __future__ import annotations

import argparse
from typing import Any

import pandas as pd

from src.config import get_database_url
from src.db import create_db_engine, init_schema, query_dataframe

SEGMENT_MATURITY_YEARS: dict[str, int] = {
    "Corporate": 4,
    "SME": 3,
    "Retail_Mortgage": 7,
    "Consumer": 3,
    "Financial_Institutions": 3,
}


def compute_ifrs9_ecl(
    portfolio_df: pd.DataFrame,
    cliff_migration_share: float = 0.20,
) -> dict[str, Any]:
    """Compute discounted 12m ECL, multi-year Lifetime ECL, and Stage 1->2 cliff effect."""
    if portfolio_df.empty:
        raise ValueError("portfolio_df must not be empty.")

    work = portfolio_df.copy()
    ecl_12m_list: list[float] = []
    ecl_life_list: list[float] = []
    ifrs9_ecl_list: list[float] = []
    maturities: list[int] = []

    for _, row in work.iterrows():
        ead = float(row["ead"])
        pd_1y = float(min(max(float(row["pd"]), 0.0), 1.0))
        lgd = float(min(max(float(row["lgd"]), 0.0), 1.0))
        rate = float(max(float(row["interest_rate"]), 0.0))
        stage = int(row["ifrs9_stage"])
        segment = str(row["segment"])
        maturity = SEGMENT_MATURITY_YEARS.get(segment, 3)

        if stage == 3:
            ecl_12m = ead * lgd
            ecl_life = ead * lgd
            active_ecl = ead * lgd
        else:
            df1 = 1.0 / (1.0 + rate)
            ecl_12m = ead * pd_1y * lgd * df1
            ecl_life = 0.0
            for year in range(1, maturity + 1):
                s_prev = (1.0 - pd_1y) ** (year - 1)
                s_curr = (1.0 - pd_1y) ** year
                marginal_pd = max(0.0, s_prev - s_curr)
                discount_factor = 1.0 / ((1.0 + rate) ** year)
                ecl_life += ead * marginal_pd * lgd * discount_factor
            active_ecl = ecl_12m if stage == 1 else ecl_life

        ecl_12m_list.append(ecl_12m)
        ecl_life_list.append(ecl_life)
        ifrs9_ecl_list.append(active_ecl)
        maturities.append(maturity)

    work["maturity_years"] = maturities
    work["ecl_12m"] = ecl_12m_list
    work["ecl_lifetime"] = ecl_life_list
    work["ifrs9_ecl"] = ifrs9_ecl_list

    total_ead = float(work["ead"].sum())
    total_ecl_12m = float(work["ecl_12m"].sum())
    total_ecl_lifetime = float(work["ecl_lifetime"].sum())
    total_ifrs9_ecl = float(work["ifrs9_ecl"].sum())

    stage1_df = work[work["ifrs9_stage"].astype(int) == 1]
    stage1_cliff_delta = float((stage1_df["ecl_lifetime"] - stage1_df["ecl_12m"]).sum())
    cliff_uplift_amount = max(0.0, stage1_cliff_delta * cliff_migration_share)
    cliff_uplift_pct = (
        (cliff_uplift_amount / total_ifrs9_ecl) * 100.0 if total_ifrs9_ecl > 0.0 else 0.0
    )
    avg_ratio = (
        (float(stage1_df["ecl_lifetime"].sum()) / float(stage1_df["ecl_12m"].sum()))
        if not stage1_df.empty and float(stage1_df["ecl_12m"].sum()) > 0.0
        else 1.0
    )

    by_stage_rows: list[dict[str, Any]] = []
    for stg in (1, 2, 3):
        sub = work[work["ifrs9_stage"].astype(int) == stg]
        if sub.empty:
            continue
        by_stage_rows.append(
            {
                "ifrs9_stage": f"Stage_{stg}",
                "count": int(len(sub)),
                "total_ead": round(float(sub["ead"].sum()), 2),
                "ecl_12m": round(float(sub["ecl_12m"].sum()), 2),
                "ecl_lifetime": round(float(sub["ecl_lifetime"].sum()), 2),
                "ifrs9_ecl": round(float(sub["ifrs9_ecl"].sum()), 2),
                "coverage_pct": round(
                    100.0 * float(sub["ifrs9_ecl"].sum()) / max(1.0, float(sub["ead"].sum())),
                    2,
                ),
            }
        )

    by_seg_rows: list[dict[str, Any]] = []
    for seg_name in sorted(work["segment"].astype(str).unique().tolist()):
        sub = work[work["segment"].astype(str) == seg_name]
        by_seg_rows.append(
            {
                "segment": seg_name,
                "maturity_years": SEGMENT_MATURITY_YEARS.get(seg_name, 3),
                "total_ead": round(float(sub["ead"].sum()), 2),
                "ecl_12m": round(float(sub["ecl_12m"].sum()), 2),
                "ecl_lifetime": round(float(sub["ecl_lifetime"].sum()), 2),
                "ifrs9_ecl": round(float(sub["ifrs9_ecl"].sum()), 2),
                "cliff_exposure": round(
                    float(
                        (
                            sub[sub["ifrs9_stage"].astype(int) == 1]["ecl_lifetime"]
                            - sub[sub["ifrs9_stage"].astype(int) == 1]["ecl_12m"]
                        ).sum()
                    ),
                    2,
                ),
            }
        )

    return {
        "total_ead": round(total_ead, 2),
        "total_ecl_12m": round(total_ecl_12m, 2),
        "total_ecl_lifetime": round(total_ecl_lifetime, 2),
        "total_ifrs9_ecl": round(total_ifrs9_ecl, 2),
        "ifrs9_coverage_pct": round((total_ifrs9_ecl / total_ead) * 100.0, 4)
        if total_ead > 0.0
        else 0.0,
        "cliff_migration_share_pct": round(cliff_migration_share * 100.0, 2),
        "cliff_uplift_amount": round(cliff_uplift_amount, 2),
        "cliff_uplift_pct": round(cliff_uplift_pct, 2),
        "avg_lifetime_to_12m_ratio": round(avg_ratio, 3),
        "by_stage": pd.DataFrame(by_stage_rows),
        "by_segment": pd.DataFrame(by_seg_rows),
    }


def run_ifrs9_ecl_analysis(
    database_url: str | None = None,
    reporting_date: str | None = None,
    cliff_migration_share: float = 0.20,
) -> dict[str, Any]:
    """Load portfolio exposures and run IFRS 9 12m vs Lifetime ECL analysis."""
    resolved_url = get_database_url(database_url)
    engine = create_db_engine(resolved_url)
    try:
        init_schema(engine)
        if reporting_date is None:
            max_df = query_dataframe(
                engine,
                "SELECT MAX(reporting_date) AS max_date FROM portfolio_exposures",
            )
            max_date = max_df.iloc[0]["max_date"]
            if max_date is None or pd.isna(max_date):
                raise ValueError("portfolio_exposures is empty; run ETL first.")
            target_date = str(max_date)
        else:
            target_date = reporting_date

        df = query_dataframe(
            engine,
            """
            SELECT segment, ead, pd, lgd, interest_rate, ifrs9_stage
            FROM portfolio_exposures
            WHERE reporting_date = :rdate
            """,
            {"rdate": target_date},
        )
    finally:
        engine.dispose()

    res = compute_ifrs9_ecl(df, cliff_migration_share=cliff_migration_share)
    res["reporting_date"] = target_date
    return res


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run IFRS 9 12-month vs Lifetime ECL and cliff effect analysis."
    )
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--reporting-date", type=str, default=None)
    parser.add_argument("--cliff-share", type=float, default=0.20)
    args = parser.parse_args()

    out = run_ifrs9_ecl_analysis(
        database_url=args.db_url,
        reporting_date=args.reporting_date,
        cliff_migration_share=args.cliff_share,
    )
    print("=== IFRS 9 ECL & Cliff Effect Summary ===")
    for key in (
        "reporting_date",
        "total_ead",
        "total_ecl_12m",
        "total_ecl_lifetime",
        "total_ifrs9_ecl",
        "ifrs9_coverage_pct",
        "cliff_uplift_amount",
        "cliff_uplift_pct",
        "avg_lifetime_to_12m_ratio",
    ):
        print(f"{key}: {out[key]:,.2f}" if isinstance(out[key], float) else f"{key}: {out[key]}")


if __name__ == "__main__":
    main()
