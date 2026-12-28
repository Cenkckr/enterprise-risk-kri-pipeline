"""Macro credit stress testing engine using Basel ASRF (Vasicek) unexpected loss."""

from __future__ import annotations

import argparse
import math
from datetime import UTC, datetime
from pathlib import Path
from statistics import NormalDist
from typing import Any
from uuid import uuid4

import numpy as np
import pandas as pd

from src.config import (
    BASELINE_CAPITAL_RATIO,
    DEFAULT_PHASE2_REPORT_PATH,
    SEGMENT_ASSET_CORRELATION,
    SEGMENT_PD_BETA,
    SQL_KRI_QUERIES_PATH,
    STRESS_SCENARIOS,
    VASICEK_CONFIDENCE_LEVEL,
    StressScenario,
    get_database_url,
)
from src.db import (
    create_db_engine,
    init_schema,
    load_named_sql_queries,
    query_dataframe,
    replace_stress_test_results,
)

_STD_NORMAL = NormalDist(0.0, 1.0)


def compute_vasicek_ul(
    ead: float,
    pd_val: float,
    lgd_val: float,
    rho: float,
    confidence: float = VASICEK_CONFIDENCE_LEVEL,
) -> float:
    """Compute Basel ASRF single-factor unexpected loss (UL) for a single exposure."""
    if ead <= 0.0 or lgd_val <= 0.0 or pd_val <= 0.0 or pd_val >= 1.0:
        return 0.0
    if not (0.0 < rho < 1.0):
        raise ValueError(f"Asset correlation rho must be in (0, 1), got {rho}")

    safe_pd = min(max(pd_val, 1e-6), 1.0 - 1e-6)
    z_pd = _STD_NORMAL.inv_cdf(safe_pd)
    z_conf = _STD_NORMAL.inv_cdf(confidence)
    conditional_pd = _STD_NORMAL.cdf(
        (z_pd + math.sqrt(rho) * z_conf) / math.sqrt(1.0 - rho)
    )
    ul = ead * lgd_val * max(0.0, conditional_pd - safe_pd)
    return float(ul)


def simulate_scenario(portfolio_df: pd.DataFrame, scenario: StressScenario) -> pd.DataFrame:
    """Apply macro shock parameters to an exposure-level portfolio DataFrame."""
    sim = portfolio_df.copy()
    is_baseline = scenario.name == "Baseline"

    stressed_pds: list[float] = []
    stressed_lgds: list[float] = []
    stressed_eads: list[float] = []
    els: list[float] = []
    uls: list[float] = []

    for _, row in sim.iterrows():
        segment = str(row["segment"])
        ead = float(row["ead"])
        pd_val = float(row["pd"])
        lgd_val = float(row["lgd"])
        collateral_val = float(row["collateral_value"])
        is_default = int(row["is_default"])

        if is_baseline:
            s_ead = ead
            s_pd = 1.0 if is_default == 1 else float(np.clip(pd_val, 0.0001, 1.0))
            s_lgd = float(np.clip(lgd_val, 0.0, 1.0))
        else:
            beta = SEGMENT_PD_BETA.get(segment, 1.0)
            s_ead = ead * scenario.ead_ccf_shock
            s_pd = (
                1.0
                if is_default == 1
                else float(np.clip(pd_val * scenario.pd_multiplier * beta, 0.0001, 1.0))
            )
            coll_penalty = scenario.collateral_haircut * 0.25 if collateral_val > 0.0 else 0.0
            s_lgd = float(np.clip(lgd_val + scenario.lgd_add_on + coll_penalty, 0.0, 1.0))

        rho = SEGMENT_ASSET_CORRELATION.get(segment, 0.15)
        el = s_ead * s_pd * s_lgd
        ul = compute_vasicek_ul(ead=s_ead, pd_val=s_pd, lgd_val=s_lgd, rho=rho)

        stressed_eads.append(s_ead)
        stressed_pds.append(s_pd)
        stressed_lgds.append(s_lgd)
        els.append(el)
        uls.append(ul)

    sim["stressed_ead"] = stressed_eads
    sim["stressed_pd"] = stressed_pds
    sim["stressed_lgd"] = stressed_lgds
    sim["stressed_el"] = els
    sim["stressed_ul"] = uls
    sim["scenario_name"] = scenario.name
    return sim


def _render_phase2_markdown(
    target_date: str,
    run_id: str,
    calculated_at: str,
    kri_latest_df: pd.DataFrame,
    breaches_df: pd.DataFrame,
    stress_df: pd.DataFrame,
) -> str:
    lines = [
        "# Faz 2 — KRI Eşik Alarmları ve Stres Testi Raporu",
        "",
        f"- **Raporlama Dönemi:** `{target_date}`",
        f"- **Stres Testi Çalışma Kimliği (`run_id`):** `{run_id}`",
        f"- **Zaman Damgası (UTC):** `{calculated_at}`",
        "",
        "## 1. Son Dönem KRI Göstergeleri",
        "",
    ]
    if kri_latest_df.empty:
        lines.append("`kri_history` tablosunda bu dönem için kayıt bulunamadı.")
    else:
        lines.extend(
            [
                "| KRI Kodu | Gösterge | Değer | Yeşil | Sarı | Kırmızı | Durum |",
                "| --- | --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for _, row in kri_latest_df.iterrows():
            lines.append(
                f"| `{row['kri_code']}` | {row['kri_name']} | {float(row['kri_value']):.2f} | "
                f"{float(row['green_threshold']):.1f} | {float(row['amber_threshold']):.1f} | "
                f"{float(row['red_threshold']):.1f} | **{row['alert_status']}** |"
            )

    lines.extend(["", "## 2. Tüm Dönemler KRI Eşik İhlalleri (Özet)", ""])
    if breaches_df.empty:
        lines.append("Aktif KRI eşik ihlali bulunmadı.")
    else:
        red_n = int((breaches_df["alert_status"] == "RED").sum())
        amber_n = int((breaches_df["alert_status"] == "AMBER").sum())
        lines.append(
            f"- Toplam ihlal kaydı: **{len(breaches_df)}** (`RED`: {red_n}, `AMBER`: {amber_n})"
        )

    lines.extend(
        [
            "",
            "## 3. Stres Testi Sonuçları (Portföy Geneli — `ALL`)",
            "",
            (
                "| Senaryo | Toplam EAD | Ağırlıklı PD (%) | Ağırlıklı LGD (%) | EL | "
                "UL (Vasicek 99.9%) | EL Oranı (%) | Sermaye Etkisi (%) | Baz'a Göre Ek EL |"
            ),
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    all_rows = stress_df[stress_df["segment"] == "ALL"]
    for _, row in all_rows.iterrows():
        lines.append(
            f"| `{row['scenario_name']}` | {float(row['total_ead']):,.2f} | "
            f"{float(row['stressed_pd_avg']) * 100.0:.2f} | "
            f"{float(row['stressed_lgd_avg']) * 100.0:.2f} | "
            f"{float(row['expected_loss']):,.2f} | {float(row['unexpected_loss']):,.2f} | "
            f"{float(row['el_rate']):.2f} | {float(row['capital_impact_ratio']):.2f} | "
            f"{float(row['incremental_el_vs_baseline']):,.2f} |"
        )

    lines.extend(
        [
            "",
            "## 4. Segment Bazlı Aşırı Olumsuz (`Severely_Adverse`) Kırılımı",
            "",
            (
                "| Segment | Toplam EAD | Ağırlıklı PD (%) | Ağırlıklı LGD (%) | EL | "
                "UL (99.9%) | EL Oranı (%) | Sermaye Etkisi (%) |"
            ),
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    seg_rows = stress_df[
        (stress_df["scenario_name"] == "Severely_Adverse") & (stress_df["segment"] != "ALL")
    ]
    for _, row in seg_rows.iterrows():
        lines.append(
            f"| `{row['segment']}` | {float(row['total_ead']):,.2f} | "
            f"{float(row['stressed_pd_avg']) * 100.0:.2f} | "
            f"{float(row['stressed_lgd_avg']) * 100.0:.2f} | "
            f"{float(row['expected_loss']):,.2f} | {float(row['unexpected_loss']):,.2f} | "
            f"{float(row['el_rate']):.2f} | {float(row['capital_impact_ratio']):.2f} |"
        )
    lines.append("")
    return "\n".join(lines)


def run_stress_test(
    database_url: str | None = None,
    reporting_date: str | None = None,
    report_path: Path | None = None,
) -> dict[str, Any]:
    """Run Baseline/Adverse/Severely_Adverse stress tests and persist segment + ALL results."""
    resolved_db_url = get_database_url(database_url)
    run_id = f"STR-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:6]}"
    calculated_at = datetime.now(UTC).isoformat(timespec="seconds")
    queries = load_named_sql_queries(SQL_KRI_QUERIES_PATH)

    engine = create_db_engine(resolved_db_url)
    try:
        init_schema(engine)
        if reporting_date is None:
            date_df = query_dataframe(
                engine,
                "SELECT MAX(reporting_date) AS max_date FROM portfolio_exposures",
            )
            max_date = date_df.iloc[0]["max_date"]
            if max_date is None or pd.isna(max_date):
                raise ValueError("portfolio_exposures is empty; run ETL before stress testing.")
            target_date = str(max_date)
        else:
            target_date = reporting_date

        portfolio_df = query_dataframe(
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
        if portfolio_df.empty:
            raise ValueError(f"No exposures found for reporting_date={target_date}")

        baseline_by_segment: dict[str, tuple[float, float]] = {}
        records: list[dict[str, Any]] = []

        for scenario in STRESS_SCENARIOS:
            sim_df = simulate_scenario(portfolio_df, scenario)
            groups: list[tuple[str, pd.DataFrame]] = [("ALL", sim_df)]
            for seg_name in sorted(sim_df["segment"].astype(str).unique().tolist()):
                groups.append((seg_name, sim_df[sim_df["segment"] == seg_name]))

            for seg_label, grp in groups:
                total_ead = float(grp["stressed_ead"].sum())
                weighted_pd = (
                    float((grp["stressed_pd"] * grp["stressed_ead"]).sum() / total_ead)
                    if total_ead > 0.0
                    else 0.0
                )
                weighted_lgd = (
                    float((grp["stressed_lgd"] * grp["stressed_ead"]).sum() / total_ead)
                    if total_ead > 0.0
                    else 0.0
                )
                expected_loss = float(grp["stressed_el"].sum())
                unexpected_loss = float(grp["stressed_ul"].sum())
                el_rate = (expected_loss / total_ead) * 100.0 if total_ead > 0.0 else 0.0

                if scenario.name == "Baseline":
                    baseline_by_segment[seg_label] = (total_ead, expected_loss)
                    capital_impact_ratio = 0.0
                else:
                    base_ead, base_el = baseline_by_segment[seg_label]
                    base_capital = base_ead * BASELINE_CAPITAL_RATIO
                    capital_impact_ratio = (
                        ((expected_loss - base_el) / base_capital) * 100.0
                        if base_capital > 0.0
                        else 0.0
                    )

                records.append(
                    {
                        "result_id": f"{target_date}__{scenario.name}__{seg_label}",
                        "run_id": run_id,
                        "reporting_date": target_date,
                        "scenario_name": scenario.name,
                        "segment": seg_label,
                        "total_ead": round(total_ead, 2),
                        "stressed_pd_avg": round(weighted_pd, 6),
                        "stressed_lgd_avg": round(weighted_lgd, 6),
                        "expected_loss": round(expected_loss, 2),
                        "unexpected_loss": round(unexpected_loss, 2),
                        "el_rate": round(el_rate, 4),
                        "capital_impact_ratio": round(capital_impact_ratio, 4),
                        "calculated_at": calculated_at,
                    }
                )

        saved_rows = replace_stress_test_results(engine, records, [target_date])

        if report_path is not None:
            kri_latest_df = query_dataframe(
                engine,
                """
                SELECT kri_code, kri_name, kri_value, green_threshold,
                       amber_threshold, red_threshold, alert_status
                FROM kri_history
                WHERE reporting_date = :rdate
                ORDER BY kri_code ASC
                """,
                {"rdate": target_date},
            )
            breaches_df = query_dataframe(engine, queries["kri_threshold_breaches"])
            stress_summary_df = query_dataframe(engine, queries["stress_scenario_summary"])
            stress_target_df = stress_summary_df[
                stress_summary_df["reporting_date"].astype(str) == target_date
            ]
            markdown = _render_phase2_markdown(
                target_date=target_date,
                run_id=run_id,
                calculated_at=calculated_at,
                kri_latest_df=kri_latest_df,
                breaches_df=breaches_df,
                stress_df=stress_target_df,
            )
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(markdown, encoding="utf-8")
    finally:
        engine.dispose()

    all_summary = [r for r in records if r["segment"] == "ALL"]
    return {
        "run_id": run_id,
        "reporting_date": target_date,
        "saved_rows": saved_rows,
        "scenarios": all_summary,
        "report_path": str(report_path) if report_path is not None else None,
        "database_url": resolved_db_url,
    }


def _simulate_custom_shock(
    portfolio_df: pd.DataFrame,
    pd_multiplier: float,
    lgd_add_on: float,
    collateral_haircut: float,
    ead_ccf_shock: float,
    rho_shift: float = 0.0,
) -> pd.DataFrame:
    """Apply custom What-If macro shocks with optional asset correlation shift."""
    sim = portfolio_df.copy()
    is_pure_baseline = (
        math.isclose(pd_multiplier, 1.0)
        and math.isclose(lgd_add_on, 0.0)
        and math.isclose(collateral_haircut, 0.0)
        and math.isclose(ead_ccf_shock, 1.0)
    )

    stressed_eads: list[float] = []
    stressed_pds: list[float] = []
    stressed_lgds: list[float] = []
    els: list[float] = []
    uls: list[float] = []

    for _, row in sim.iterrows():
        segment = str(row["segment"])
        ead = float(row["ead"])
        pd_val = float(row["pd"])
        lgd_val = float(row["lgd"])
        collateral_val = float(row["collateral_value"])
        is_default = int(row["is_default"])

        if is_pure_baseline:
            s_ead = ead
            s_pd = 1.0 if is_default == 1 else float(np.clip(pd_val, 0.0001, 1.0))
            s_lgd = float(np.clip(lgd_val, 0.0, 1.0))
        else:
            beta = SEGMENT_PD_BETA.get(segment, 1.0)
            s_ead = ead * ead_ccf_shock
            s_pd = (
                1.0
                if is_default == 1
                else float(np.clip(pd_val * pd_multiplier * beta, 0.0001, 1.0))
            )
            coll_penalty = collateral_haircut * 0.25 if collateral_val > 0.0 else 0.0
            s_lgd = float(np.clip(lgd_val + lgd_add_on + coll_penalty, 0.0, 1.0))

        base_rho = SEGMENT_ASSET_CORRELATION.get(segment, 0.15)
        rho = float(np.clip(base_rho + rho_shift, 0.01, 0.95))
        el = s_ead * s_pd * s_lgd
        ul = compute_vasicek_ul(ead=s_ead, pd_val=s_pd, lgd_val=s_lgd, rho=rho)

        stressed_eads.append(s_ead)
        stressed_pds.append(s_pd)
        stressed_lgds.append(s_lgd)
        els.append(el)
        uls.append(ul)

    sim["stressed_ead"] = stressed_eads
    sim["stressed_pd"] = stressed_pds
    sim["stressed_lgd"] = stressed_lgds
    sim["stressed_el"] = els
    sim["stressed_ul"] = uls
    return sim


def run_what_if_scenario(
    portfolio_df: pd.DataFrame,
    pd_multiplier: float = 1.0,
    lgd_add_on: float = 0.0,
    collateral_haircut: float = 0.0,
    ead_ccf_shock: float = 1.0,
    rho_shift: float = 0.0,
) -> dict[str, Any]:
    """Run an interactive What-If stress simulation against the portfolio Baseline."""
    if portfolio_df.empty:
        raise ValueError("portfolio_df must not be empty.")

    baseline_sim = simulate_scenario(portfolio_df, STRESS_SCENARIOS[0])
    base_ead = float(baseline_sim["stressed_ead"].sum())
    base_el = float(baseline_sim["stressed_el"].sum())
    base_capital = base_ead * BASELINE_CAPITAL_RATIO

    custom_sim = _simulate_custom_shock(
        portfolio_df=portfolio_df,
        pd_multiplier=pd_multiplier,
        lgd_add_on=lgd_add_on,
        collateral_haircut=collateral_haircut,
        ead_ccf_shock=ead_ccf_shock,
        rho_shift=rho_shift,
    )

    total_ead = float(custom_sim["stressed_ead"].sum())
    weighted_pd = (
        float((custom_sim["stressed_pd"] * custom_sim["stressed_ead"]).sum() / total_ead)
        if total_ead > 0.0
        else 0.0
    )
    weighted_lgd = (
        float((custom_sim["stressed_lgd"] * custom_sim["stressed_ead"]).sum() / total_ead)
        if total_ead > 0.0
        else 0.0
    )
    expected_loss = float(custom_sim["stressed_el"].sum())
    unexpected_loss = float(custom_sim["stressed_ul"].sum())
    el_rate = (expected_loss / total_ead) * 100.0 if total_ead > 0.0 else 0.0
    incremental_el = expected_loss - base_el
    capital_impact_ratio = (
        (incremental_el / base_capital) * 100.0 if base_capital > 0.0 else 0.0
    )

    seg_rows: list[dict[str, Any]] = []
    for seg_name in sorted(custom_sim["segment"].astype(str).unique().tolist()):
        grp = custom_sim[custom_sim["segment"] == seg_name]
        s_ead = float(grp["stressed_ead"].sum())
        s_el = float(grp["stressed_el"].sum())
        s_ul = float(grp["stressed_ul"].sum())
        seg_rows.append(
            {
                "segment": seg_name,
                "total_ead": round(s_ead, 2),
                "stressed_pd_pct": round(
                    float((grp["stressed_pd"] * grp["stressed_ead"]).sum() / s_ead) * 100.0, 2
                )
                if s_ead > 0.0
                else 0.0,
                "stressed_lgd_pct": round(
                    float((grp["stressed_lgd"] * grp["stressed_ead"]).sum() / s_ead) * 100.0, 2
                )
                if s_ead > 0.0
                else 0.0,
                "expected_loss": round(s_el, 2),
                "unexpected_loss": round(s_ul, 2),
                "el_rate_pct": round((s_el / s_ead) * 100.0, 2) if s_ead > 0.0 else 0.0,
            }
        )

    return {
        "total_ead": round(total_ead, 2),
        "weighted_pd": round(weighted_pd, 6),
        "weighted_lgd": round(weighted_lgd, 6),
        "expected_loss": round(expected_loss, 2),
        "unexpected_loss": round(unexpected_loss, 2),
        "el_rate": round(el_rate, 4),
        "incremental_el": round(incremental_el, 2),
        "capital_impact_ratio": round(capital_impact_ratio, 4),
        "segment_breakdown": pd.DataFrame(seg_rows),
    }


def compute_reverse_stress_test(
    portfolio_df: pd.DataFrame,
    target_capital_erosion_pct: float = 50.0,
    lgd_add_on: float = 0.10,
    collateral_haircut: float = 0.20,
    ead_ccf_shock: float = 1.05,
    max_pd_multiplier: float = 15.0,
    tolerance: float = 0.05,
    max_iter: int = 40,
) -> dict[str, Any]:
    """Find minimum PD multiplier causing target Tier-1 capital erosion via bisection."""
    if portfolio_df.empty:
        raise ValueError("portfolio_df must not be empty.")
    if target_capital_erosion_pct <= 0.0:
        raise ValueError("target_capital_erosion_pct must be > 0.")

    low = 1.0
    high = max(1.0, max_pd_multiplier)

    low_res = run_what_if_scenario(
        portfolio_df,
        pd_multiplier=low,
        lgd_add_on=lgd_add_on,
        collateral_haircut=collateral_haircut,
        ead_ccf_shock=ead_ccf_shock,
    )
    if float(low_res["capital_impact_ratio"]) >= target_capital_erosion_pct:
        return {
            "status": "BREACHED_AT_BASE",
            "target_capital_erosion_pct": round(target_capital_erosion_pct, 2),
            "required_pd_multiplier": round(low, 4),
            "achieved_erosion_pct": round(float(low_res["capital_impact_ratio"]), 2),
            "expected_loss": low_res["expected_loss"],
            "unexpected_loss": low_res["unexpected_loss"],
            "iterations": 0,
        }

    high_res = run_what_if_scenario(
        portfolio_df,
        pd_multiplier=high,
        lgd_add_on=lgd_add_on,
        collateral_haircut=collateral_haircut,
        ead_ccf_shock=ead_ccf_shock,
    )
    if float(high_res["capital_impact_ratio"]) < target_capital_erosion_pct:
        return {
            "status": "NOT_REACHED",
            "target_capital_erosion_pct": round(target_capital_erosion_pct, 2),
            "required_pd_multiplier": None,
            "achieved_erosion_pct": round(float(high_res["capital_impact_ratio"]), 2),
            "max_achievable_erosion_pct": round(float(high_res["capital_impact_ratio"]), 2),
            "expected_loss": high_res["expected_loss"],
            "unexpected_loss": high_res["unexpected_loss"],
            "iterations": 0,
        }

    best_mid = high
    best_res = high_res
    iterations = 0
    for step in range(1, max_iter + 1):
        iterations = step
        mid = (low + high) / 2.0
        mid_res = run_what_if_scenario(
            portfolio_df,
            pd_multiplier=mid,
            lgd_add_on=lgd_add_on,
            collateral_haircut=collateral_haircut,
            ead_ccf_shock=ead_ccf_shock,
        )
        erosion = float(mid_res["capital_impact_ratio"])
        best_mid = mid
        best_res = mid_res
        if abs(erosion - target_capital_erosion_pct) <= tolerance or (high - low) <= 1e-4:
            break
        if erosion < target_capital_erosion_pct:
            low = mid
        else:
            high = mid

    return {
        "status": "SOLVED",
        "target_capital_erosion_pct": round(target_capital_erosion_pct, 2),
        "required_pd_multiplier": round(best_mid, 4),
        "achieved_erosion_pct": round(float(best_res["capital_impact_ratio"]), 2),
        "expected_loss": best_res["expected_loss"],
        "unexpected_loss": best_res["unexpected_loss"],
        "iterations": iterations,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run macro credit stress tests (Baseline / Adverse / Severely_Adverse)."
    )
    parser.add_argument("--reporting-date", type=str, default=None)
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--report", type=Path, default=DEFAULT_PHASE2_REPORT_PATH)
    args = parser.parse_args()

    result = run_stress_test(
        database_url=args.db_url,
        reporting_date=args.reporting_date,
        report_path=args.report,
    )
    print("=== Phase 2 Stress Test Summary ===")
    print(f"run_id: {result['run_id']}")
    print(f"reporting_date: {result['reporting_date']}")
    print(f"saved_rows: {result['saved_rows']}")
    print(f"report_path: {result['report_path']}")
    for row in result["scenarios"]:
        print(
            f"  {row['scenario_name']}: EAD={row['total_ead']:,.2f} "
            f"PD={row['stressed_pd_avg'] * 100:.2f}% "
            f"LGD={row['stressed_lgd_avg'] * 100:.2f}% "
            f"EL={row['expected_loss']:,.2f} "
            f"UL={row['unexpected_loss']:,.2f} "
            f"EL_rate={row['el_rate']:.2f}% "
            f"cap_impact={row['capital_impact_ratio']:.2f}%"
        )


if __name__ == "__main__":
    main()
