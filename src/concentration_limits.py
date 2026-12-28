"""Concentration risk (HHI) and Basel Large Exposure (LEX) limit monitoring."""

from __future__ import annotations

import argparse
from typing import Any

import pandas as pd

from src.config import BASELINE_CAPITAL_RATIO, get_database_url
from src.db import create_db_engine, init_schema, query_dataframe

HHI_AMBER: float = 1500.0
HHI_RED: float = 2500.0
BASEL_LEX_LIMIT_PCT: float = 25.0
BASEL_LEX_WARN_PCT: float = 15.0
SECTOR_CAP_PCT: float = 25.0
REGION_CAP_PCT: float = 30.0


def compute_hhi(shares: pd.Series[float]) -> float:
    """Compute Herfindahl-Hirschman Index (0..10000) from exposure amounts or shares."""
    vals = shares.dropna().astype(float)
    total = float(vals.sum())
    if total <= 0.0:
        return 0.0
    norm = (vals / total) * 100.0
    return round(float((norm**2).sum()), 2)


def _hhi_status(hhi: float) -> str:
    if hhi >= HHI_RED:
        return "RED"
    if hhi >= HHI_AMBER:
        return "AMBER"
    return "GREEN"


def evaluate_concentration_and_limits(portfolio_df: pd.DataFrame) -> dict[str, Any]:
    """Compute HHI indices, Basel LEX single-name limits, and sector/region cap usage."""
    if portfolio_df.empty:
        raise ValueError("portfolio_df must not be empty.")

    total_ead = float(portfolio_df["ead"].sum())
    tier1_capital = total_ead * BASELINE_CAPITAL_RATIO

    obl_grp = portfolio_df.groupby("obligor_id", as_index=False)["ead"].sum()
    sec_grp = portfolio_df.groupby("sector", as_index=False)["ead"].sum()
    reg_grp = portfolio_df.groupby("region", as_index=False)["ead"].sum()

    obligor_hhi = compute_hhi(obl_grp["ead"])
    sector_hhi = compute_hhi(sec_grp["ead"])
    region_hhi = compute_hhi(reg_grp["ead"])

    # Basel Large Exposure (LEX) check
    obl_grp = obl_grp.sort_values("ead", ascending=False).reset_index(drop=True)
    obl_grp["pct_of_tier1"] = (
        (obl_grp["ead"] / tier1_capital) * 100.0 if tier1_capital > 0.0 else 0.0
    )
    obl_grp["utilization_pct"] = (obl_grp["pct_of_tier1"] / BASEL_LEX_LIMIT_PCT) * 100.0
    obl_grp["status"] = obl_grp["pct_of_tier1"].apply(
        lambda v: "RED"
        if v > BASEL_LEX_LIMIT_PCT
        else ("AMBER" if v >= BASEL_LEX_WARN_PCT else "GREEN")
    )
    lex_watch = obl_grp[obl_grp["pct_of_tier1"] >= BASEL_LEX_WARN_PCT].copy()
    lex_watch["ead"] = lex_watch["ead"].round(2)
    lex_watch["pct_of_tier1"] = lex_watch["pct_of_tier1"].round(2)
    lex_watch["utilization_pct"] = lex_watch["utilization_pct"].round(2)

    # Sector cap utilization
    sec_grp = sec_grp.sort_values("ead", ascending=False).reset_index(drop=True)
    sec_grp["share_pct"] = (sec_grp["ead"] / total_ead) * 100.0 if total_ead > 0.0 else 0.0
    sec_grp["cap_pct"] = SECTOR_CAP_PCT
    sec_grp["status"] = sec_grp["share_pct"].apply(
        lambda v: "RED"
        if v > SECTOR_CAP_PCT
        else ("AMBER" if v >= SECTOR_CAP_PCT * 0.85 else "GREEN")
    )
    sec_grp["ead"] = sec_grp["ead"].round(2)
    sec_grp["share_pct"] = sec_grp["share_pct"].round(2)

    # Region cap utilization
    reg_grp = reg_grp.sort_values("ead", ascending=False).reset_index(drop=True)
    reg_grp["share_pct"] = (reg_grp["ead"] / total_ead) * 100.0 if total_ead > 0.0 else 0.0
    reg_grp["cap_pct"] = REGION_CAP_PCT
    reg_grp["status"] = reg_grp["share_pct"].apply(
        lambda v: "RED"
        if v > REGION_CAP_PCT
        else ("AMBER" if v >= REGION_CAP_PCT * 0.85 else "GREEN")
    )
    reg_grp["ead"] = reg_grp["ead"].round(2)
    reg_grp["share_pct"] = reg_grp["share_pct"].round(2)

    breach_count = (
        int((obl_grp["status"] == "RED").sum())
        + int((sec_grp["status"] == "RED").sum())
        + int((reg_grp["status"] == "RED").sum())
    )
    warn_count = (
        int((obl_grp["status"] == "AMBER").sum())
        + int((sec_grp["status"] == "AMBER").sum())
        + int((reg_grp["status"] == "AMBER").sum())
    )

    return {
        "total_ead": round(total_ead, 2),
        "tier1_capital": round(tier1_capital, 2),
        "obligor_hhi": obligor_hhi,
        "obligor_hhi_status": _hhi_status(obligor_hhi),
        "sector_hhi": sector_hhi,
        "sector_hhi_status": _hhi_status(sector_hhi),
        "region_hhi": region_hhi,
        "region_hhi_status": _hhi_status(region_hhi),
        "breach_count": breach_count,
        "warn_count": warn_count,
        "lex_watch": lex_watch,
        "sector_limits": sec_grp,
        "region_limits": reg_grp,
    }


def run_concentration_analysis(
    database_url: str | None = None,
    reporting_date: str | None = None,
) -> dict[str, Any]:
    """Load portfolio exposures and evaluate HHI concentration and Basel LEX limits."""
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
            SELECT obligor_id, sector, region, ead
            FROM portfolio_exposures
            WHERE reporting_date = :rdate
            """,
            {"rdate": target_date},
        )
    finally:
        engine.dispose()

    res = evaluate_concentration_and_limits(df)
    res["reporting_date"] = target_date
    return res


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run HHI concentration and Basel LEX large exposure monitoring."
    )
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--reporting-date", type=str, default=None)
    args = parser.parse_args()

    out = run_concentration_analysis(database_url=args.db_url, reporting_date=args.reporting_date)
    print("=== Concentration & Limit Monitoring Summary ===")
    print(f"reporting_date: {out['reporting_date']}")
    print(f"obligor_hhi: {out['obligor_hhi']} ({out['obligor_hhi_status']})")
    print(f"sector_hhi: {out['sector_hhi']} ({out['sector_hhi_status']})")
    print(f"region_hhi: {out['region_hhi']} ({out['region_hhi_status']})")
    print(f"breaches (RED): {out['breach_count']} | warnings (AMBER): {out['warn_count']}")


if __name__ == "__main__":
    main()
