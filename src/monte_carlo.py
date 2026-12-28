"""Vectorized multi-factor Gaussian Copula Monte Carlo credit portfolio simulator."""

from __future__ import annotations

import argparse
import math
from statistics import NormalDist
from typing import Any

import numpy as np
import pandas as pd

from src.config import SEGMENT_ASSET_CORRELATION, get_database_url
from src.db import create_db_engine, init_schema, query_dataframe
from src.stress_test import compute_vasicek_ul

_STD_NORMAL = NormalDist(0.0, 1.0)


def simulate_portfolio_losses(
    portfolio_df: pd.DataFrame,
    n_simulations: int = 5000,
    seed: int = 42,
    macro_weight: float = 0.65,
) -> dict[str, Any]:
    """Simulate obligor-level joint default losses and concentration capital add-on."""
    if portfolio_df.empty:
        raise ValueError("portfolio_df must not be empty.")
    if n_simulations < 100:
        raise ValueError("n_simulations must be >= 100.")
    if not (0.0 <= macro_weight <= 1.0):
        raise ValueError("macro_weight must be in [0, 1].")

    # Aggregate exposures to obligor level so joint defaults capture single-name concentration
    obl_rows: list[dict[str, Any]] = []
    for obligor_id, grp in portfolio_df.groupby("obligor_id", sort=True):
        total_ead = float(grp["ead"].sum())
        if total_ead <= 0.0:
            continue
        w_pd = float((grp["pd"] * grp["ead"]).sum() / total_ead)
        w_lgd = float((grp["lgd"] * grp["ead"]).sum() / total_ead)
        is_def = int((grp["is_default"].astype(int) == 1).all())
        dom_seg = str(grp.sort_values("ead", ascending=False).iloc[0]["segment"])
        dom_sec = str(grp.sort_values("ead", ascending=False).iloc[0]["sector"])
        obl_rows.append(
            {
                "obligor_id": str(obligor_id),
                "segment": dom_seg,
                "sector": dom_sec,
                "ead": total_ead,
                "pd": 1.0 if is_def == 1 else float(np.clip(w_pd, 1e-6, 1.0 - 1e-6)),
                "lgd": float(np.clip(w_lgd, 0.0, 1.0)),
                "is_default": is_def,
                "rho": SEGMENT_ASSET_CORRELATION.get(dom_seg, 0.15),
            }
        )

    obl_df = pd.DataFrame(obl_rows)
    n_obl = len(obl_df)
    ead_arr = obl_df["ead"].to_numpy(dtype=float)
    lgd_arr = obl_df["lgd"].to_numpy(dtype=float)
    pd_arr = obl_df["pd"].to_numpy(dtype=float)
    rho_arr = obl_df["rho"].to_numpy(dtype=float)
    is_def_arr = obl_df["is_default"].to_numpy(dtype=int)

    lgd_loss_arr = ead_arr * lgd_arr
    analytical_el = float(np.sum(ead_arr * pd_arr * lgd_arr))
    vasicek_ul = float(
        sum(
            compute_vasicek_ul(
                ead=float(row["ead"]),
                pd_val=float(row["pd"]),
                lgd_val=float(row["lgd"]),
                rho=SEGMENT_ASSET_CORRELATION.get(str(row["segment"]), 0.15),
            )
            for _, row in portfolio_df.iterrows()
        )
    )

    thresholds = np.array(
        [
            np.inf if d == 1 else _STD_NORMAL.inv_cdf(float(p))
            for p, d in zip(pd_arr, is_def_arr, strict=True)
        ],
        dtype=float,
    )

    sectors = sorted(obl_df["sector"].unique().tolist())
    sector_map = {s: idx for idx, s in enumerate(sectors)}
    obl_sector_idx = np.array([sector_map[s] for s in obl_df["sector"]], dtype=int)

    rng = np.random.default_rng(seed)
    z_macro = rng.standard_normal((n_simulations, 1))
    z_sector = rng.standard_normal((n_simulations, len(sectors)))
    sec_comp = z_sector[:, obl_sector_idx]

    w_macro = math.sqrt(macro_weight)
    w_sec = math.sqrt(1.0 - macro_weight)
    systematic = w_macro * z_macro + w_sec * sec_comp
    idio = rng.standard_normal((n_simulations, n_obl))

    sqrt_rho = np.sqrt(rho_arr)[None, :]
    sqrt_one_minus_rho = np.sqrt(1.0 - rho_arr)[None, :]
    asset_returns = sqrt_rho * systematic + sqrt_one_minus_rho * idio
    defaults = asset_returns < thresholds[None, :]
    losses = defaults.astype(float) @ lgd_loss_arr

    sim_mean = float(np.mean(losses))
    var_95 = float(np.quantile(losses, 0.95))
    var_99 = float(np.quantile(losses, 0.99))
    var_999 = float(np.quantile(losses, 0.999))
    cvar_975 = float(np.mean(losses[losses >= float(np.quantile(losses, 0.975))]))
    cvar_99 = float(np.mean(losses[losses >= var_99]))
    ec_999 = max(0.0, var_999 - sim_mean)
    conc_addon = ec_999 - vasicek_ul

    return {
        "n_simulations": n_simulations,
        "seed": seed,
        "obligor_count": n_obl,
        "analytical_el": round(analytical_el, 2),
        "simulated_mean_loss": round(sim_mean, 2),
        "var_95": round(var_95, 2),
        "var_99": round(var_99, 2),
        "var_999": round(var_999, 2),
        "cvar_975": round(cvar_975, 2),
        "cvar_99": round(cvar_99, 2),
        "economic_capital_999": round(ec_999, 2),
        "vasicek_ul": round(vasicek_ul, 2),
        "concentration_addon": round(conc_addon, 2),
        "losses": losses,
    }


def run_monte_carlo_simulation(
    database_url: str | None = None,
    reporting_date: str | None = None,
    n_simulations: int = 5000,
    seed: int = 42,
) -> dict[str, Any]:
    """Load portfolio exposures for target date and run Monte Carlo economic capital."""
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
            SELECT obligor_id, segment, sector, ead, pd, lgd, is_default
            FROM portfolio_exposures
            WHERE reporting_date = :rdate
            """,
            {"rdate": target_date},
        )
    finally:
        engine.dispose()

    res = simulate_portfolio_losses(df, n_simulations=n_simulations, seed=seed)
    res["reporting_date"] = target_date
    return res


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run multi-factor Gaussian Copula Monte Carlo economic capital simulation."
    )
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--reporting-date", type=str, default=None)
    parser.add_argument("--n-simulations", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    out = run_monte_carlo_simulation(
        database_url=args.db_url,
        reporting_date=args.reporting_date,
        n_simulations=args.n_simulations,
        seed=args.seed,
    )
    print("=== Monte Carlo Economic Capital Summary ===")
    for key in (
        "reporting_date",
        "n_simulations",
        "obligor_count",
        "analytical_el",
        "simulated_mean_loss",
        "var_95",
        "var_99",
        "var_999",
        "cvar_975",
        "economic_capital_999",
        "vasicek_ul",
        "concentration_addon",
    ):
        print(f"{key}: {out[key]:,.2f}" if isinstance(out[key], float) else f"{key}: {out[key]}")


if __name__ == "__main__":
    main()
