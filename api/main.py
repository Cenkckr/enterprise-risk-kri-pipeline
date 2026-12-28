"""FastAPI REST API exposing KRI alerts, stress tests, IFRS 9 ECL, and Monte Carlo VaR."""

from __future__ import annotations

from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from src.attribution import run_attribution_analysis
from src.concentration_limits import run_concentration_analysis
from src.config import SQL_KRI_QUERIES_PATH
from src.db import create_db_engine, init_schema, load_named_sql_queries, query_dataframe
from src.ifrs9_ecl import run_ifrs9_ecl_analysis
from src.kri_forecasting import run_kri_forecasting
from src.monte_carlo import run_monte_carlo_simulation
from src.raroc_capital import run_raroc_analysis
from src.stress_test import compute_reverse_stress_test, run_what_if_scenario

app = FastAPI(
    title="Enterprise Risk, KRI & Stress Testing API",
    version="1.0.0",
    description=(
        "REST API for KRI threshold monitoring, Basel ASRF / What-If / Reverse stress testing, "
        "IFRS 9 Lifetime ECL, Monte Carlo economic capital, and EL root-cause attribution."
    ),
)


class WhatIfRequest(BaseModel):
    reporting_date: str | None = None
    pd_multiplier: float = Field(default=1.65, ge=1.0, le=10.0)
    lgd_add_on: float = Field(default=0.08, ge=0.0, le=0.50)
    collateral_haircut: float = Field(default=0.15, ge=0.0, le=0.80)
    ead_ccf_shock: float = Field(default=1.05, ge=0.80, le=1.50)
    rho_shift: float = Field(default=0.0, ge=-0.10, le=0.30)


class ReverseStressRequest(BaseModel):
    reporting_date: str | None = None
    target_capital_erosion_pct: float = Field(default=50.0, gt=0.0, le=200.0)
    lgd_add_on: float = Field(default=0.10, ge=0.0, le=0.50)
    collateral_haircut: float = Field(default=0.20, ge=0.0, le=0.80)
    ead_ccf_shock: float = Field(default=1.05, ge=0.80, le=1.50)
    max_pd_multiplier: float = Field(default=15.0, ge=1.0, le=50.0)


def _load_exposures(reporting_date: str | None = None) -> tuple[str, pd.DataFrame]:
    engine = create_db_engine()
    try:
        init_schema(engine)
        if reporting_date is None:
            max_df = query_dataframe(
                engine,
                "SELECT MAX(reporting_date) AS max_date FROM portfolio_exposures",
            )
            max_date = max_df.iloc[0]["max_date"]
            if max_date is None or pd.isna(max_date):
                raise HTTPException(status_code=404, detail="No portfolio data loaded.")
            target_date = str(max_date)
        else:
            target_date = reporting_date

        df = query_dataframe(
            engine,
            """
            SELECT reporting_date, exposure_id, obligor_id, segment, sector, region,
                   internal_rating, ead, pd, lgd, days_past_due, ifrs9_stage,
                   collateral_value, interest_rate, is_default
            FROM portfolio_exposures
            WHERE reporting_date = :rdate
            """,
            {"rdate": target_date},
        )
    finally:
        engine.dispose()

    if df.empty:
        raise HTTPException(status_code=404, detail=f"No exposures for {target_date}.")
    return target_date, df


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/kris/latest")
def get_latest_kris() -> dict[str, Any]:
    engine = create_db_engine()
    try:
        init_schema(engine)
        max_df = query_dataframe(engine, "SELECT MAX(reporting_date) AS max_date FROM kri_history")
        max_date = max_df.iloc[0]["max_date"]
        if max_date is None or pd.isna(max_date):
            return {"reporting_date": None, "kris": []}
        target_date = str(max_date)
        df = query_dataframe(
            engine,
            """
            SELECT kri_code, kri_name, kri_value, unit,
                   green_threshold, amber_threshold, red_threshold,
                   direction, alert_status
            FROM kri_history
            WHERE reporting_date = :rdate
            ORDER BY kri_code ASC
            """,
            {"rdate": target_date},
        )
    finally:
        engine.dispose()
    return {"reporting_date": target_date, "kris": df.to_dict(orient="records")}


@app.get("/api/v1/kris/breaches")
def get_kri_breaches() -> dict[str, Any]:
    queries = load_named_sql_queries(SQL_KRI_QUERIES_PATH)
    engine = create_db_engine()
    try:
        init_schema(engine)
        df = query_dataframe(engine, queries["kri_threshold_breaches"])
    finally:
        engine.dispose()
    return {"count": int(len(df)), "breaches": df.to_dict(orient="records")}


@app.get("/api/v1/stress/summary")
def get_stress_summary() -> dict[str, Any]:
    queries = load_named_sql_queries(SQL_KRI_QUERIES_PATH)
    engine = create_db_engine()
    try:
        init_schema(engine)
        df = query_dataframe(engine, queries["stress_scenario_summary"])
    finally:
        engine.dispose()
    return {"count": int(len(df)), "results": df.to_dict(orient="records")}


@app.post("/api/v1/stress/what-if")
def post_what_if(req: WhatIfRequest) -> dict[str, Any]:
    target_date, exposures = _load_exposures(req.reporting_date)
    result = run_what_if_scenario(
        portfolio_df=exposures,
        pd_multiplier=req.pd_multiplier,
        lgd_add_on=req.lgd_add_on,
        collateral_haircut=req.collateral_haircut,
        ead_ccf_shock=req.ead_ccf_shock,
        rho_shift=req.rho_shift,
    )
    seg_records = result["segment_breakdown"].to_dict(orient="records")
    return {
        "reporting_date": target_date,
        **{k: v for k, v in result.items() if k != "segment_breakdown"},
        "segment_breakdown": seg_records,
    }


@app.post("/api/v1/stress/reverse")
def post_reverse_stress(req: ReverseStressRequest) -> dict[str, Any]:
    target_date, exposures = _load_exposures(req.reporting_date)
    result = compute_reverse_stress_test(
        portfolio_df=exposures,
        target_capital_erosion_pct=req.target_capital_erosion_pct,
        lgd_add_on=req.lgd_add_on,
        collateral_haircut=req.collateral_haircut,
        ead_ccf_shock=req.ead_ccf_shock,
        max_pd_multiplier=req.max_pd_multiplier,
    )
    return {"reporting_date": target_date, **result}


@app.get("/api/v1/attribution/latest")
def get_latest_attribution() -> dict[str, Any]:
    res = run_attribution_analysis()
    return {
        "prev_date": res["prev_date"],
        "curr_date": res["curr_date"],
        "prev_total_el": res["prev_total_el"],
        "curr_total_el": res["curr_total_el"],
        "delta_total_el": res["delta_total_el"],
        "delta_npl_ead": res["delta_npl_ead"],
        "by_segment": res["by_segment"].to_dict(orient="records"),
        "by_sector": res["by_sector"].to_dict(orient="records"),
        "top_obligors": res["top_obligors"].to_dict(orient="records"),
        "narrative": res["narrative"],
    }


@app.get("/api/v1/ifrs9/ecl")
def get_ifrs9_ecl(
    reporting_date: str | None = Query(default=None),
    cliff_migration_share: float = Query(default=0.20, ge=0.0, le=1.0),
) -> dict[str, Any]:
    res = run_ifrs9_ecl_analysis(
        reporting_date=reporting_date,
        cliff_migration_share=cliff_migration_share,
    )
    return {
        **{k: v for k, v in res.items() if k not in {"by_stage", "by_segment"}},
        "by_stage": res["by_stage"].to_dict(orient="records"),
        "by_segment": res["by_segment"].to_dict(orient="records"),
    }


@app.get("/api/v1/economic-capital/monte-carlo")
def get_monte_carlo(
    reporting_date: str | None = Query(default=None),
    n_simulations: int = Query(default=2000, ge=100, le=20000),
    seed: int = Query(default=42),
) -> dict[str, Any]:
    res = run_monte_carlo_simulation(
        reporting_date=reporting_date,
        n_simulations=n_simulations,
        seed=seed,
    )
    return {k: v for k, v in res.items() if k != "losses"}


@app.get("/api/v1/capital/raroc")
def get_capital_raroc(reporting_date: str | None = Query(default=None)) -> dict[str, Any]:
    res = run_raroc_analysis(reporting_date=reporting_date)
    return {
        **{k: v for k, v in res.items() if k != "by_segment"},
        "by_segment": res["by_segment"].to_dict(orient="records"),
    }


@app.get("/api/v1/limits/concentration")
def get_concentration_limits(reporting_date: str | None = Query(default=None)) -> dict[str, Any]:
    res = run_concentration_analysis(reporting_date=reporting_date)
    return {
        **{
            k: v
            for k, v in res.items()
            if k not in {"lex_watch", "sector_limits", "region_limits"}
        },
        "lex_watch": res["lex_watch"].to_dict(orient="records"),
        "sector_limits": res["sector_limits"].to_dict(orient="records"),
        "region_limits": res["region_limits"].to_dict(orient="records"),
    }


@app.get("/api/v1/kris/forecast")
def get_kri_forecast(horizon: int = Query(default=2, ge=1, le=4)) -> dict[str, Any]:
    return run_kri_forecasting(horizon=horizon)
