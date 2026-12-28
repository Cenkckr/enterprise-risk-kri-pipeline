"""KRI early-warning projection using Holt double exponential smoothing."""

from __future__ import annotations

import argparse
import math
from typing import Any

import numpy as np
import pandas as pd

from src.config import KRI_DEFINITIONS, get_database_url
from src.db import create_db_engine, init_schema, query_dataframe
from src.kri_engine import evaluate_kri_status


def forecast_series_holt(
    values: list[float],
    horizon: int = 2,
    alpha: float = 0.6,
    beta: float = 0.3,
) -> dict[str, Any]:
    """Forecast a short quarterly series using Holt linear trend smoothing."""
    if not values:
        raise ValueError("values must not be empty.")
    if horizon < 1:
        raise ValueError("horizon must be >= 1.")

    if len(values) == 1:
        flat = [round(float(values[0]), 4)] * horizon
        return {"point_forecasts": flat, "lower_90": flat, "upper_90": flat, "residual_std": 0.0}

    level = float(values[0])
    trend = float(values[1] - values[0])
    residuals: list[float] = []

    for actual in values[1:]:
        fitted = level + trend
        residuals.append(float(actual) - fitted)
        prev_level = level
        level = alpha * float(actual) + (1.0 - alpha) * fitted
        trend = beta * (level - prev_level) + (1.0 - beta) * trend

    residual_std = float(np.std(residuals, ddof=1)) if len(residuals) >= 2 else abs(residuals[0])
    z90 = 1.645
    point_forecasts: list[float] = []
    lower_90: list[float] = []
    upper_90: list[float] = []
    for h in range(1, horizon + 1):
        pt = level + h * trend
        band = z90 * residual_std * math.sqrt(h)
        point_forecasts.append(round(pt, 4))
        lower_90.append(round(pt - band, 4))
        upper_90.append(round(pt + band, 4))

    return {
        "point_forecasts": point_forecasts,
        "lower_90": lower_90,
        "upper_90": upper_90,
        "residual_std": round(residual_std, 4),
    }


def _next_quarter_end(date_str: str, steps: int = 1) -> str:
    dt = pd.Timestamp(date_str)
    for _ in range(steps):
        dt = dt + pd.offsets.QuarterEnd(1)
    return str(dt.strftime("%Y-%m-%d"))


def run_kri_forecasting(
    database_url: str | None = None,
    horizon: int = 2,
) -> dict[str, Any]:
    """Generate Holt early-warning forecasts for portfolio KRIs with >= 3 quarters of history."""
    resolved_url = get_database_url(database_url)
    engine = create_db_engine(resolved_url)
    try:
        init_schema(engine)
        hist_df = query_dataframe(
            engine,
            """
            SELECT reporting_date, kri_code, kri_value
            FROM kri_history
            ORDER BY kri_code ASC, reporting_date ASC
            """,
        )
    finally:
        engine.dispose()

    if hist_df.empty:
        return {
            "horizon": horizon,
            "is_forecast": True,
            "forecasts": [],
            "early_warnings": [],
            "projected_red_count": 0,
        }

    kri_map = {d.code: d for d in KRI_DEFINITIONS}
    forecast_rows: list[dict[str, Any]] = []
    early_warnings: list[dict[str, Any]] = []
    projected_red_count = 0

    for kri_code, grp in hist_df.groupby("kri_code", sort=True):
        code = str(kri_code)
        if code not in kri_map or len(grp) < 3:
            continue
        ordered = grp.sort_values("reporting_date")
        vals = [float(v) for v in ordered["kri_value"].tolist()]
        last_date = str(ordered["reporting_date"].iloc[-1])
        defn = kri_map[code]

        fc = forecast_series_holt(vals, horizon=horizon)
        for step_idx in range(horizon):
            f_date = _next_quarter_end(last_date, steps=step_idx + 1)
            pt_val = float(fc["point_forecasts"][step_idx])
            proj_status = evaluate_kri_status(pt_val, defn)
            row = {
                "kri_code": code,
                "kri_name": defn.name,
                "forecast_date": f_date,
                "horizon_step": step_idx + 1,
                "point_forecast": pt_val,
                "lower_90": float(fc["lower_90"][step_idx]),
                "upper_90": float(fc["upper_90"][step_idx]),
                "projected_status": proj_status,
                "is_forecast": True,
            }
            forecast_rows.append(row)
            if proj_status == "RED":
                projected_red_count += 1
                early_warnings.append(row)

    return {
        "horizon": horizon,
        "is_forecast": True,
        "forecasts": forecast_rows,
        "early_warnings": early_warnings,
        "projected_red_count": projected_red_count,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Holt linear trend early-warning forecasting on KRI history."
    )
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--horizon", type=int, default=2)
    args = parser.parse_args()

    out = run_kri_forecasting(database_url=args.db_url, horizon=args.horizon)
    print(f"=== KRI Early-Warning Forecast (horizon={out['horizon']}Q, is_forecast=True) ===")
    print(f"total_forecasts: {len(out['forecasts'])} | projected_RED: {out['projected_red_count']}")
    for row in out["forecasts"][:6]:
        print(
            f"  {row['kri_code']} @ {row['forecast_date']}: {row['point_forecast']:.2f} "
            f"[{row['lower_90']:.2f}, {row['upper_90']:.2f}] -> {row['projected_status']}"
        )


if __name__ == "__main__":
    main()
