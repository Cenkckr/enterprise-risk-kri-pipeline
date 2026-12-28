"""Deterministic QoQ Expected Loss (EL) & NPL root-cause attribution."""

from __future__ import annotations

import argparse
from typing import Any

import pandas as pd

from src.config import get_database_url
from src.db import create_db_engine, init_schema, query_dataframe


def _group_delta(
    prev_df: pd.DataFrame,
    curr_df: pd.DataFrame,
    key_col: str,
) -> pd.DataFrame:
    prev_grp = (
        prev_df.groupby(key_col, as_index=False)["expected_loss"]
        .sum()
        .rename(columns={"expected_loss": "prev_el"})
    )
    curr_grp = (
        curr_df.groupby(key_col, as_index=False)["expected_loss"]
        .sum()
        .rename(columns={"expected_loss": "curr_el"})
    )
    merged = prev_grp.merge(curr_grp, on=key_col, how="outer").fillna(0.0)
    merged["delta_el"] = merged["curr_el"] - merged["prev_el"]
    merged = merged.sort_values("delta_el", ascending=False).reset_index(drop=True)
    merged["prev_el"] = merged["prev_el"].round(2)
    merged["curr_el"] = merged["curr_el"].round(2)
    merged["delta_el"] = merged["delta_el"].round(2)
    return merged


def compute_el_attribution(
    exposures_df: pd.DataFrame,
    prev_date: str,
    curr_date: str,
) -> dict[str, Any]:
    """Decompose exact QoQ ΔEL into segment, sector, and top-5 obligor contributions."""
    prev_df = exposures_df[exposures_df["reporting_date"].astype(str) == prev_date].copy()
    curr_df = exposures_df[exposures_df["reporting_date"].astype(str) == curr_date].copy()
    if prev_df.empty or curr_df.empty:
        raise ValueError(f"Missing data for attribution window {prev_date} -> {curr_date}.")

    prev_el = float(prev_df["expected_loss"].sum())
    curr_el = float(curr_df["expected_loss"].sum())
    delta_el = curr_el - prev_el

    prev_npl_ead = float(prev_df[prev_df["is_default"].astype(int) == 1]["ead"].sum())
    curr_npl_ead = float(curr_df[curr_df["is_default"].astype(int) == 1]["ead"].sum())
    delta_npl_ead = curr_npl_ead - prev_npl_ead

    by_segment = _group_delta(prev_df, curr_df, "segment")
    by_sector = _group_delta(prev_df, curr_df, "sector")
    by_obligor = _group_delta(prev_df, curr_df, "obligor_id").head(5)

    direction_word = "artış" if delta_el >= 0 else "azalış"
    narrative = [
        (
            f"Toplam Beklenen Kayıp (EL) {prev_date} -> {curr_date} arasında "
            f"{prev_el:,.2f} -> {curr_el:,.2f} ({delta_el:+,.2f}, {direction_word}) değişti."
        ),
        (
            f"Temerrütteki (NPL) EAD değişimi: {prev_npl_ead:,.2f} -> {curr_npl_ead:,.2f} "
            f"({delta_npl_ead:+,.2f})."
        ),
    ]
    if not by_segment.empty:
        top_seg = by_segment.iloc[0]
        narrative.append(
            f"En yüksek segment katkısı: `{top_seg['segment']}` "
            f"({float(top_seg['delta_el']):+,.2f})."
        )
    if not by_sector.empty:
        top_sec = by_sector.iloc[0]
        narrative.append(
            f"En yüksek sektör katkısı: `{top_sec['sector']}` ({float(top_sec['delta_el']):+,.2f})."
        )
    if not by_obligor.empty:
        top_obl = by_obligor.iloc[0]
        narrative.append(
            f"En yüksek tekil müşteri katkısı: `{top_obl['obligor_id']}` "
            f"({float(top_obl['delta_el']):+,.2f})."
        )

    return {
        "prev_date": prev_date,
        "curr_date": curr_date,
        "prev_total_el": round(prev_el, 2),
        "curr_total_el": round(curr_el, 2),
        "delta_total_el": round(delta_el, 2),
        "prev_npl_ead": round(prev_npl_ead, 2),
        "curr_npl_ead": round(curr_npl_ead, 2),
        "delta_npl_ead": round(delta_npl_ead, 2),
        "by_segment": by_segment,
        "by_sector": by_sector,
        "top_obligors": by_obligor,
        "narrative": narrative,
    }


def run_attribution_analysis(
    database_url: str | None = None,
    prev_date: str | None = None,
    curr_date: str | None = None,
) -> dict[str, Any]:
    """Run deterministic QoQ EL root-cause attribution from database exposures."""
    resolved_url = get_database_url(database_url)
    engine = create_db_engine(resolved_url)
    try:
        init_schema(engine)
        exposures_df = query_dataframe(
            engine,
            """
            SELECT reporting_date, obligor_id, segment, sector, ead, expected_loss, is_default
            FROM portfolio_exposures
            ORDER BY reporting_date ASC
            """,
        )
    finally:
        engine.dispose()

    dates = sorted(exposures_df["reporting_date"].astype(str).unique().tolist())
    if len(dates) < 2:
        raise ValueError("At least 2 reporting dates are required for attribution analysis.")

    p_date = prev_date or dates[-2]
    c_date = curr_date or dates[-1]
    return compute_el_attribution(exposures_df, p_date, c_date)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run deterministic QoQ Expected Loss attribution analysis."
    )
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--prev-date", type=str, default=None)
    parser.add_argument("--curr-date", type=str, default=None)
    args = parser.parse_args()

    out = run_attribution_analysis(
        database_url=args.db_url,
        prev_date=args.prev_date,
        curr_date=args.curr_date,
    )
    print("=== EL Root-Cause Attribution ===")
    for line in out["narrative"]:
        print(f"- {line}")


if __name__ == "__main__":
    main()
