"""Basel III RWA, CET1 ratio, RAROC, and EVA capital allocation engine."""

from __future__ import annotations

import argparse
from typing import Any

import pandas as pd

from src.config import BASELINE_CAPITAL_RATIO, SEGMENT_ASSET_CORRELATION, get_database_url
from src.db import create_db_engine, init_schema, query_dataframe
from src.stress_test import compute_vasicek_ul

FUNDING_COST_RATE: float = 0.045
OPERATING_COST_RATE: float = 0.008
HURDLE_RATE: float = 0.15
REGULATORY_CAPITAL_MIN_RATIO: float = 0.08
CAPITAL_FLOOR_RATIO: float = 0.02


def compute_raroc_and_rwa(portfolio_df: pd.DataFrame) -> dict[str, Any]:
    """Compute exposure/segment Basel III RWA, allocated capital, RAROC, and EVA."""
    if portfolio_df.empty:
        raise ValueError("portfolio_df must not be empty.")

    work = portfolio_df.copy()
    rwa_list: list[float] = []
    cap_list: list[float] = []
    net_inc_list: list[float] = []
    eva_list: list[float] = []

    for _, row in work.iterrows():
        ead = float(row["ead"])
        pd_val = float(row["pd"])
        lgd_val = float(row["lgd"])
        rate = float(row["interest_rate"])
        is_default = int(row["is_default"])
        segment = str(row["segment"])
        rho = SEGMENT_ASSET_CORRELATION.get(segment, 0.15)

        if is_default == 1:
            rwa = ead * 1.0
        else:
            ul = compute_vasicek_ul(ead=ead, pd_val=pd_val, lgd_val=lgd_val, rho=rho)
            rwa = 12.5 * ul

        allocated_capital = max(rwa * REGULATORY_CAPITAL_MIN_RATIO, ead * CAPITAL_FLOOR_RATIO)
        interest_income = ead * rate
        funding_cost = ead * FUNDING_COST_RATE
        operating_cost = ead * OPERATING_COST_RATE
        expected_loss = ead * pd_val * lgd_val
        net_income = interest_income - funding_cost - operating_cost - expected_loss
        eva = net_income - (allocated_capital * HURDLE_RATE)

        rwa_list.append(rwa)
        cap_list.append(allocated_capital)
        net_inc_list.append(net_income)
        eva_list.append(eva)

    work["rwa"] = rwa_list
    work["allocated_capital"] = cap_list
    work["net_risk_adj_income"] = net_inc_list
    work["eva"] = eva_list

    total_ead = float(work["ead"].sum())
    total_rwa = float(work["rwa"].sum())
    total_cap = float(work["allocated_capital"].sum())
    total_net_inc = float(work["net_risk_adj_income"].sum())
    total_eva = float(work["eva"].sum())
    cet1_capital = total_ead * BASELINE_CAPITAL_RATIO

    seg_rows: list[dict[str, Any]] = []
    for seg_name in sorted(work["segment"].astype(str).unique().tolist()):
        grp = work[work["segment"].astype(str) == seg_name]
        s_ead = float(grp["ead"].sum())
        s_rwa = float(grp["rwa"].sum())
        s_cap = float(grp["allocated_capital"].sum())
        s_net = float(grp["net_risk_adj_income"].sum())
        s_eva = float(grp["eva"].sum())
        s_raroc = (s_net / s_cap) * 100.0 if s_cap > 0.0 else 0.0
        # Pricing gap (bps): extra yield needed on EAD to reach HURDLE_RATE (negative if needed)
        pricing_gap_bps = (s_eva / s_ead) * 10_000.0 if s_ead > 0.0 else 0.0
        seg_rows.append(
            {
                "segment": seg_name,
                "total_ead": round(s_ead, 2),
                "total_rwa": round(s_rwa, 2),
                "rwa_density_pct": round((s_rwa / s_ead) * 100.0, 2) if s_ead > 0.0 else 0.0,
                "allocated_capital": round(s_cap, 2),
                "net_income": round(s_net, 2),
                "raroc_pct": round(s_raroc, 2),
                "eva": round(s_eva, 2),
                "pricing_gap_bps": round(pricing_gap_bps, 1),
            }
        )

    seg_df = pd.DataFrame(seg_rows)
    value_creating = int((seg_df["eva"] >= 0.0).sum()) if not seg_df.empty else 0
    value_destroying = int((seg_df["eva"] < 0.0).sum()) if not seg_df.empty else 0

    return {
        "total_ead": round(total_ead, 2),
        "total_rwa": round(total_rwa, 2),
        "rwa_density_pct": round((total_rwa / total_ead) * 100.0, 2) if total_ead > 0.0 else 0.0,
        "cet1_capital": round(cet1_capital, 2),
        "cet1_ratio_pct": round((cet1_capital / total_rwa) * 100.0, 2) if total_rwa > 0.0 else 0.0,
        "allocated_capital": round(total_cap, 2),
        "net_risk_adj_income": round(total_net_inc, 2),
        "portfolio_raroc_pct": round((total_net_inc / total_cap) * 100.0, 2)
        if total_cap > 0.0
        else 0.0,
        "total_eva": round(total_eva, 2),
        "hurdle_rate_pct": round(HURDLE_RATE * 100.0, 2),
        "value_creating_segments": value_creating,
        "value_destroying_segments": value_destroying,
        "by_segment": seg_df,
    }


def run_raroc_analysis(
    database_url: str | None = None,
    reporting_date: str | None = None,
) -> dict[str, Any]:
    """Load portfolio exposures and run Basel III RWA / RAROC / EVA analysis."""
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
            SELECT segment, ead, pd, lgd, interest_rate, is_default
            FROM portfolio_exposures
            WHERE reporting_date = :rdate
            """,
            {"rdate": target_date},
        )
    finally:
        engine.dispose()

    res = compute_raroc_and_rwa(df)
    res["reporting_date"] = target_date
    return res


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Basel III RWA, CET1, RAROC, and EVA analysis."
    )
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--reporting-date", type=str, default=None)
    args = parser.parse_args()

    out = run_raroc_analysis(database_url=args.db_url, reporting_date=args.reporting_date)
    print("=== Basel III RWA / RAROC / EVA Summary ===")
    for key in (
        "reporting_date",
        "total_ead",
        "total_rwa",
        "rwa_density_pct",
        "cet1_ratio_pct",
        "portfolio_raroc_pct",
        "total_eva",
    ):
        print(f"{key}: {out[key]:,.2f}" if isinstance(out[key], float) else f"{key}: {out[key]}")


if __name__ == "__main__":
    main()
