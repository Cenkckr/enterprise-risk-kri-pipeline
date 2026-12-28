"""Deterministic synthetic enterprise credit risk portfolio generator."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import (
    DEFAULT_RAW_CSV,
    REPORTING_DATES,
    VALID_RATINGS,
    VALID_REGIONS,
    VALID_SECTORS,
    VALID_SEGMENTS,
)

SEGMENT_PROBS: tuple[float, ...] = (0.28, 0.27, 0.20, 0.17, 0.08)

SEGMENT_EAD_PARAMS: dict[str, tuple[float, float]] = {
    "Corporate": (14.6, 0.65),
    "SME": (12.8, 0.60),
    "Retail_Mortgage": (12.1, 0.45),
    "Consumer": (10.1, 0.55),
    "Financial_Institutions": (15.1, 0.50),
}

SEGMENT_LGD_RANGE: dict[str, tuple[float, float]] = {
    "Corporate": (0.30, 0.55),
    "SME": (0.38, 0.62),
    "Retail_Mortgage": (0.15, 0.35),
    "Consumer": (0.50, 0.78),
    "Financial_Institutions": (0.20, 0.40),
}

SEGMENT_COLLATERAL_RATIO: dict[str, tuple[float, float]] = {
    "Corporate": (0.45, 1.25),
    "SME": (0.35, 1.05),
    "Retail_Mortgage": (1.05, 1.65),
    "Consumer": (0.00, 0.30),
    "Financial_Institutions": (0.60, 1.30),
}

BASE_RATING_PROBS: tuple[float, ...] = (0.06, 0.12, 0.22, 0.26, 0.17, 0.10, 0.05, 0.02)

RATING_PD_RANGE: dict[str, tuple[float, float]] = {
    "AAA": (0.0002, 0.0010),
    "AA": (0.0010, 0.0030),
    "A": (0.0030, 0.0080),
    "BBB": (0.0080, 0.0220),
    "BB": (0.0220, 0.0550),
    "B": (0.0550, 0.1200),
    "CCC": (0.1200, 0.2800),
    "D": (1.0000, 1.0000),
}

RATING_BASE_RATE: dict[str, float] = {
    "AAA": 0.045,
    "AA": 0.052,
    "A": 0.060,
    "BBB": 0.074,
    "BB": 0.095,
    "B": 0.125,
    "CCC": 0.165,
    "D": 0.190,
}


def _shifted_rating_probs(period_index: int) -> np.ndarray:
    """Apply gradual credit migration pressure across reporting quarters."""
    probs = np.array(BASE_RATING_PROBS, dtype=float)
    shift = min(0.015 * period_index, 0.075)
    probs[0] = max(0.02, probs[0] - shift * 0.20)
    probs[1] = max(0.05, probs[1] - shift * 0.30)
    probs[2] = max(0.10, probs[2] - shift * 0.50)
    probs[5] += shift * 0.35
    probs[6] += shift * 0.35
    probs[7] += shift * 0.30
    return probs / probs.sum()


def _inject_realistic_anomalies(df: pd.DataFrame) -> pd.DataFrame:
    """Inject a small deterministic set of data quality defects for pipeline verification."""
    mutated = df.copy()
    if len(mutated) < 40:
        return mutated

    # 3 missing values (pd / ead / obligor_id)
    mutated.loc[mutated.index[2], "pd"] = np.nan
    mutated.loc[mutated.index[5], "ead"] = np.nan
    mutated.loc[mutated.index[8], "obligor_id"] = ""

    # 2 negative EAD (domain ERROR)
    mutated.loc[mutated.index[11], "ead"] = -150000.0
    mutated.loc[mutated.index[14], "ead"] = -2500.0

    # 2 PD > 1.0 (domain ERROR)
    mutated.loc[mutated.index[17], "pd"] = 1.24
    mutated.loc[mutated.index[20], "pd"] = 1.05

    # 2 invalid categorical values (domain ERROR)
    mutated.loc[mutated.index[23], "segment"] = "Unknown_Segment"
    mutated.loc[mutated.index[26], "internal_rating"] = "Z-"

    # 3 severe Basel/IFRS 9 consistency violations (DPD >= 90 but Stage 1 / non-default)
    for idx in (29, 31, 33):
        mutated.loc[mutated.index[idx], "days_past_due"] = 120
        mutated.loc[mutated.index[idx], "ifrs9_stage"] = 1
        mutated.loc[mutated.index[idx], "is_default"] = 0
        mutated.loc[mutated.index[idx], "internal_rating"] = "BBB"

    # 2 early-warning consistency violations (30 <= DPD < 90 but Stage 1 -> WARN, retained)
    for idx in (35, 37):
        mutated.loc[mutated.index[idx], "days_past_due"] = 45
        mutated.loc[mutated.index[idx], "ifrs9_stage"] = 1
        mutated.loc[mutated.index[idx], "is_default"] = 0
        mutated.loc[mutated.index[idx], "internal_rating"] = "BB"

    # 2 valid extreme corporate EAD outliers (statistical IQR WARN, retained)
    for idx, extreme_ead in ((1, 95_000_000.0), (4, 110_000_000.0)):
        mutated.loc[mutated.index[idx], "segment"] = "Corporate"
        mutated.loc[mutated.index[idx], "ead"] = extreme_ead
        mutated.loc[mutated.index[idx], "collateral_value"] = round(extreme_ead * 0.9, 2)

    # 2 duplicate primary key rows
    dup_rows = mutated.iloc[[6, 9]].copy()
    mutated = pd.concat([mutated, dup_rows], ignore_index=True)
    return mutated


def generate_synthetic_portfolio(
    n_exposures_per_period: int = 500,
    periods: tuple[str, ...] = REPORTING_DATES,
    seed: int = 42,
    inject_anomalies: bool = True,
) -> pd.DataFrame:
    """Generate a reproducible multi-quarter enterprise credit risk portfolio."""
    rng = np.random.default_rng(seed)

    # Obligor pool (120 entities) with skewed weights to create realistic concentration
    n_obligors = 120
    obligor_ids = [f"OBL-{i:04d}" for i in range(1, n_obligors + 1)]
    raw_weights = rng.lognormal(mean=0.0, sigma=0.75, size=n_obligors)
    obligor_weights = raw_weights / raw_weights.sum()

    # Persistent attributes per obligor
    obligor_segment = rng.choice(VALID_SEGMENTS, size=n_obligors, p=SEGMENT_PROBS)
    obligor_sector = rng.choice(VALID_SECTORS, size=n_obligors)
    obligor_region = rng.choice(VALID_REGIONS, size=n_obligors)

    rows: list[dict[str, object]] = []
    for p_idx, rdate in enumerate(periods):
        rating_probs = _shifted_rating_probs(p_idx)
        chosen_obligor_indices = rng.choice(
            n_obligors, size=n_exposures_per_period, p=obligor_weights
        )
        chosen_ratings = rng.choice(VALID_RATINGS, size=n_exposures_per_period, p=rating_probs)

        for i in range(n_exposures_per_period):
            obl_idx = int(chosen_obligor_indices[i])
            segment = str(obligor_segment[obl_idx])
            sector = str(obligor_sector[obl_idx]) if segment != "Financial_Institutions" else (
                "Financials"
            )
            region = str(obligor_region[obl_idx])
            rating = str(chosen_ratings[i])

            mu, sigma = SEGMENT_EAD_PARAMS[segment]
            ead = round(float(rng.lognormal(mean=mu, sigma=sigma)), 2)

            pd_low, pd_high = RATING_PD_RANGE[rating]
            pd_multiplier = 1.0 + 0.08 * p_idx
            pd_val = float(np.clip(rng.uniform(pd_low, pd_high) * pd_multiplier, 0.0001, 1.0))

            lgd_low, lgd_high = SEGMENT_LGD_RANGE[segment]
            lgd_val = float(rng.uniform(lgd_low, lgd_high))

            coll_low, coll_high = SEGMENT_COLLATERAL_RATIO[segment]
            if segment == "Consumer" and rng.random() < 0.65:
                collateral_value = 0.0
            else:
                collateral_value = round(float(ead * rng.uniform(coll_low, coll_high)), 2)

            # Consistent DPD, IFRS 9 Stage, and default flag
            if rating == "D":
                dpd = int(rng.integers(90, 271))
                stage = 3
                is_default = 1
                pd_val = 1.0
            elif rating == "CCC":
                roll = float(rng.random())
                if roll < 0.35 + 0.03 * p_idx:
                    dpd = int(rng.integers(30, 89))
                    stage = 2
                else:
                    dpd = int(rng.integers(0, 29))
                    stage = 2
                is_default = 0
            elif rating == "B":
                roll = float(rng.random())
                if roll < 0.25 + 0.02 * p_idx:
                    dpd = int(rng.integers(30, 89))
                    stage = 2
                else:
                    dpd = int(rng.integers(0, 20))
                    stage = 1
                is_default = 0
            else:
                dpd = int(rng.integers(0, 15)) if rng.random() < 0.08 else 0
                stage = 1
                is_default = 0

            interest_rate = float(
                np.clip(RATING_BASE_RATE[rating] + rng.normal(0.0, 0.008), 0.01, 0.45)
            )

            rows.append(
                {
                    "reporting_date": rdate,
                    "exposure_id": f"EXP-{i + 1:05d}",
                    "obligor_id": obligor_ids[obl_idx],
                    "segment": segment,
                    "sector": sector,
                    "region": region,
                    "internal_rating": rating,
                    "ead": ead,
                    "pd": round(pd_val, 6),
                    "lgd": round(lgd_val, 6),
                    "days_past_due": dpd,
                    "ifrs9_stage": stage,
                    "collateral_value": collateral_value,
                    "interest_rate": round(interest_rate, 6),
                    "is_default": is_default,
                }
            )

    df = pd.DataFrame(rows)
    if inject_anomalies:
        df = _inject_realistic_anomalies(df)
    return df


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate deterministic synthetic enterprise credit risk portfolio CSV."
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_RAW_CSV)
    parser.add_argument("--per-period", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-anomalies", action="store_true")
    args = parser.parse_args()

    df = generate_synthetic_portfolio(
        n_exposures_per_period=args.per_period,
        seed=args.seed,
        inject_anomalies=not args.no_anomalies,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.output, index=False)
    print(f"Generated {len(df)} rows -> {args.output}")


if __name__ == "__main__":
    main()
