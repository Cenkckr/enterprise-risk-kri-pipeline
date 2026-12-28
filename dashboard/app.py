"""Streamlit KRI monitoring, stress testing, and executive risk dashboard."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import inspect

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.attribution import run_attribution_analysis  # noqa: E402
from src.concentration_limits import run_concentration_analysis  # noqa: E402
from src.config import SQL_KRI_QUERIES_PATH, get_database_url  # noqa: E402
from src.db import (  # noqa: E402
    create_db_engine,
    init_schema,
    load_named_sql_queries,
    query_dataframe,
)
from src.etl import run_etl  # noqa: E402
from src.ifrs9_ecl import run_ifrs9_ecl_analysis  # noqa: E402
from src.kri_engine import run_kri_monitoring  # noqa: E402
from src.kri_forecasting import run_kri_forecasting  # noqa: E402
from src.model_validation import run_model_validation  # noqa: E402
from src.monte_carlo import run_monte_carlo_simulation  # noqa: E402
from src.raroc_capital import run_raroc_analysis  # noqa: E402
from src.report_generator import (  # noqa: E402
    collect_report_context,
    render_html_report,
    render_markdown_report,
)
from src.stress_test import (  # noqa: E402
    compute_reverse_stress_test,
    run_stress_test,
    run_what_if_scenario,
)

STATUS_COLORS: dict[str, str] = {
    "GREEN": "#22c55e",
    "AMBER": "#f59e0b",
    "RED": "#ef4444",
}


def ensure_pipeline_data(database_url: str | None = None) -> None:
    """Bootstrap ETL, KRI, and stress test outputs if the database is empty."""
    resolved_url = get_database_url(database_url)
    engine = create_db_engine(resolved_url)
    try:
        init_schema(engine)
        tables = set(inspect(engine).get_table_names())
        if "portfolio_exposures" not in tables:
            needs_bootstrap = True
        else:
            cnt_df = query_dataframe(engine, "SELECT COUNT(*) AS cnt FROM portfolio_exposures")
            needs_bootstrap = int(cnt_df.iloc[0]["cnt"]) == 0
    finally:
        engine.dispose()

    if needs_bootstrap:
        run_etl(database_url=resolved_url, generate_if_missing=True)
        run_kri_monitoring(database_url=resolved_url)
        run_stress_test(database_url=resolved_url)


def load_dashboard_data(database_url: str | None = None) -> dict[str, pd.DataFrame]:
    """Load all dashboard datasets from the configured database using portable SQL."""
    resolved_url = get_database_url(database_url)
    queries = load_named_sql_queries(SQL_KRI_QUERIES_PATH)
    engine = create_db_engine(resolved_url)
    try:
        init_schema(engine)
        return {
            "quarterly_kris": query_dataframe(engine, queries["quarterly_portfolio_kris"]),
            "kri_history": query_dataframe(
                engine,
                """
                SELECT reporting_date, kri_code, kri_name, kri_value, unit,
                       green_threshold, amber_threshold, red_threshold,
                       direction, alert_status
                FROM kri_history
                ORDER BY reporting_date ASC, kri_code ASC
                """,
            ),
            "kri_trends": query_dataframe(engine, queries["kri_period_trends"]),
            "kri_breaches": query_dataframe(engine, queries["kri_threshold_breaches"]),
            "segment_breakdown": query_dataframe(engine, queries["segment_risk_breakdown"]),
            "stress_summary": query_dataframe(engine, queries["stress_scenario_summary"]),
            "dq_runs": query_dataframe(
                engine,
                """
                SELECT run_id, run_timestamp, source_file, total_rows, valid_rows,
                       quarantined_rows, missing_value_count, outlier_count,
                       schema_violation_count, consistency_violation_count,
                       quality_score, status
                FROM data_quality_runs
                ORDER BY run_timestamp DESC
                """,
            ),
            "dq_issues": query_dataframe(
                engine,
                """
                SELECT run_id, check_type, severity, column_name, affected_rows, description
                FROM data_quality_issues
                ORDER BY affected_rows DESC
                """,
            ),
        }
    finally:
        engine.dispose()


def load_exposures_for_date(
    reporting_date: str,
    database_url: str | None = None,
) -> pd.DataFrame:
    """Load exposure-level rows for a specific reporting date for What-If simulations."""
    resolved_url = get_database_url(database_url)
    engine = create_db_engine(resolved_url)
    try:
        return query_dataframe(
            engine,
            """
            SELECT reporting_date, exposure_id, obligor_id, segment, sector, region,
                   internal_rating, ead, pd, lgd, days_past_due, ifrs9_stage,
                   collateral_value, interest_rate, is_default
            FROM portfolio_exposures
            WHERE reporting_date = :rdate
            """,
            {"rdate": reporting_date},
        )
    finally:
        engine.dispose()


def build_kri_trend_figure(kri_history_df: pd.DataFrame, selected_kri_code: str) -> go.Figure:
    """Build quarterly KRI trend line chart with Amber and Red threshold reference lines."""
    sub = kri_history_df[kri_history_df["kri_code"] == selected_kri_code].sort_values(
        "reporting_date"
    )
    fig = go.Figure()
    if sub.empty:
        fig.update_layout(title="KRI trend verisi bulunamadı")
        return fig

    marker_colors = [STATUS_COLORS.get(str(s), "#38bdf8") for s in sub["alert_status"]]
    fig.add_trace(
        go.Scatter(
            x=sub["reporting_date"].astype(str),
            y=sub["kri_value"],
            mode="lines+markers",
            name=selected_kri_code,
            line={"color": "#38bdf8", "width": 3},
            marker={"size": 10, "color": marker_colors, "line": {"color": "#0f172a", "width": 1.5}},
        )
    )
    amber_thr = float(sub.iloc[0]["amber_threshold"])
    red_thr = float(sub.iloc[0]["red_threshold"])
    fig.add_hline(
        y=amber_thr,
        line_dash="dash",
        line_color="#f59e0b",
        annotation_text=f"Amber ({amber_thr:.1f})",
    )
    fig.add_hline(
        y=red_thr,
        line_dash="dot",
        line_color="#ef4444",
        annotation_text=f"Red ({red_thr:.1f})",
    )
    fig.update_layout(
        title=f"{sub.iloc[0]['kri_name']} — Çeyreklik Trend",
        xaxis_title="Raporlama Dönemi",
        yaxis_title="Değer",
        height=380,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
    )
    return fig


def build_stress_comparison_figure(stress_all_df: pd.DataFrame) -> go.Figure:
    """Build grouped bar chart comparing EL and Vasicek 99.9% UL across scenarios."""
    fig = go.Figure()
    if stress_all_df.empty:
        fig.update_layout(title="Stres testi verisi bulunamadı")
        return fig

    order = ["Baseline", "Adverse", "Severely_Adverse"]
    ordered = stress_all_df.copy()
    ordered["_ord"] = ordered["scenario_name"].map({n: i for i, n in enumerate(order)})
    ordered = ordered.sort_values("_ord")

    fig.add_trace(
        go.Bar(
            x=ordered["scenario_name"],
            y=ordered["expected_loss"],
            name="Expected Loss (EL)",
            marker_color="#f59e0b",
        )
    )
    fig.add_trace(
        go.Bar(
            x=ordered["scenario_name"],
            y=ordered["unexpected_loss"],
            name="Unexpected Loss (UL 99.9%)",
            marker_color="#ef4444",
        )
    )
    fig.update_layout(
        title="Senaryo Bazlı EL vs. UL (Vasicek 99.9%)",
        barmode="group",
        xaxis_title="Senaryo",
        yaxis_title="Tutar",
        height=360,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
    )
    return fig


def build_capital_impact_figure(stress_all_df: pd.DataFrame) -> go.Figure:
    """Build bar chart of capital impact ratio (%) across stress scenarios."""
    fig = go.Figure()
    if stress_all_df.empty:
        fig.update_layout(title="Sermaye etki verisi bulunamadı")
        return fig

    order = ["Baseline", "Adverse", "Severely_Adverse"]
    ordered = stress_all_df.copy()
    ordered["_ord"] = ordered["scenario_name"].map({n: i for i, n in enumerate(order)})
    ordered = ordered.sort_values("_ord")
    colors = ["#22c55e", "#f59e0b", "#ef4444"]

    fig.add_trace(
        go.Bar(
            x=ordered["scenario_name"],
            y=ordered["capital_impact_ratio"],
            marker_color=colors[: len(ordered)],
            text=[f"{float(v):.2f}%" for v in ordered["capital_impact_ratio"]],
            textposition="auto",
            name="Sermaye Etkisi (%)",
        )
    )
    fig.update_layout(
        title="Baz Sermaye Tamponu Üzerindeki Ek EL Etkisi (%)",
        xaxis_title="Senaryo",
        yaxis_title="Sermaye Etkisi (%)",
        height=360,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
    )
    return fig


def build_monte_carlo_histogram(mc_result: dict[str, Any]) -> go.Figure:
    """Build portfolio loss distribution histogram with VaR 99.9% and CVaR 97.5% lines."""
    losses = mc_result["losses"]
    fig = go.Figure(
        data=[
            go.Histogram(
                x=losses,
                nbinsx=45,
                marker_color="#38bdf8",
                opacity=0.85,
                name="Kayıp Dağılımı",
            )
        ]
    )
    var999 = float(mc_result["var_999"])
    cvar975 = float(mc_result["cvar_975"])
    fig.add_vline(
        x=cvar975,
        line_dash="dash",
        line_color="#f59e0b",
        annotation_text=f"CVaR 97.5% ({_format_compact_currency(cvar975)})",
    )
    fig.add_vline(
        x=var999,
        line_dash="dot",
        line_color="#ef4444",
        annotation_text=f"VaR 99.9% ({_format_compact_currency(var999)})",
    )
    fig.update_layout(
        title=f"Monte Carlo Kayıp Dağılımı ({mc_result['n_simulations']} simülasyon)",
        xaxis_title="Toplam Portföy Kaybı",
        yaxis_title="Frekans",
        height=360,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
    )
    return fig


def build_attribution_waterfall(attr_result: dict[str, Any]) -> go.Figure:
    """Build QoQ EL change attribution waterfall chart by segment."""
    seg_df = attr_result["by_segment"]
    labels = [f"Önceki EL ({attr_result['prev_date']})"]
    measures = ["absolute"]
    values = [float(attr_result["prev_total_el"])]

    for _, row in seg_df.iterrows():
        labels.append(str(row["segment"]))
        measures.append("relative")
        values.append(float(row["delta_el"]))

    labels.append(f"Güncel EL ({attr_result['curr_date']})")
    measures.append("total")
    values.append(float(attr_result["curr_total_el"]))

    fig = go.Figure(
        go.Waterfall(
            x=labels,
            measure=measures,
            y=values,
            increasing={"marker": {"color": "#ef4444"}},
            decreasing={"marker": {"color": "#22c55e"}},
            totals={"marker": {"color": "#38bdf8"}},
        )
    )
    fig.update_layout(
        title="Çeyreklik EL Değişimi — Segment Katkı Şelalesi (Attribution)",
        yaxis_title="Beklenen Kayıp (EL)",
        height=360,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
    )
    return fig


def build_raroc_figure(seg_raroc_df: pd.DataFrame, hurdle_pct: float = 15.0) -> go.Figure:
    """Build segment RAROC (%) bar chart with hurdle rate line."""
    fig = go.Figure()
    if seg_raroc_df.empty:
        fig.update_layout(title="RAROC verisi bulunamadı")
        return fig
    colors = ["#22c55e" if float(v) >= hurdle_pct else "#ef4444" for v in seg_raroc_df["raroc_pct"]]
    fig.add_trace(
        go.Bar(
            x=seg_raroc_df["segment"],
            y=seg_raroc_df["raroc_pct"],
            marker_color=colors,
            text=[f"{float(v):.1f}%" for v in seg_raroc_df["raroc_pct"]],
            textposition="auto",
            name="RAROC (%)",
        )
    )
    fig.add_hline(
        y=hurdle_pct,
        line_dash="dash",
        line_color="#f59e0b",
        annotation_text=f"Hurdle ({hurdle_pct:.0f}%)",
    )
    fig.update_layout(
        title="Segment Bazlı RAROC (%) vs. Hurdle Rate",
        xaxis_title="Segment",
        yaxis_title="RAROC (%)",
        height=350,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
    )
    return fig


def build_kri_forecast_figure(
    kri_history_df: pd.DataFrame,
    forecast_rows: list[dict[str, Any]],
    kri_code: str,
) -> go.Figure:
    """Build KRI actual history + Holt forecast + 90% confidence band chart."""
    fig = go.Figure()
    hist = kri_history_df[kri_history_df["kri_code"] == kri_code].sort_values("reporting_date")
    fcs = [r for r in forecast_rows if r["kri_code"] == kri_code]
    if not hist.empty:
        fig.add_trace(
            go.Scatter(
                x=hist["reporting_date"].astype(str),
                y=hist["kri_value"],
                mode="lines+markers",
                name="Gerçekleşen",
                line={"color": "#38bdf8", "width": 3},
            )
        )
    if fcs:
        fx = [str(r["forecast_date"]) for r in fcs]
        fy = [float(r["point_forecast"]) for r in fcs]
        f_hi = [float(r["upper_90"]) for r in fcs]
        f_lo = [float(r["lower_90"]) for r in fcs]
        fig.add_trace(
            go.Scatter(
                x=fx,
                y=f_hi,
                mode="lines",
                line={"width": 0},
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=fx,
                y=f_lo,
                mode="lines",
                fill="tonexty",
                fillcolor="rgba(245, 158, 11, 0.20)",
                line={"width": 0},
                name="%90 Tahmin Bandı",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=fx,
                y=fy,
                mode="lines+markers",
                name="Holt Tahmini",
                line={"color": "#f59e0b", "width": 3, "dash": "dash"},
            )
        )
    fig.update_layout(
        title=f"{kri_code} — Tarihsel & Holt Erken Uyarı Projeksiyonu",
        xaxis_title="Dönem",
        yaxis_title="Değer",
        height=350,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
    )
    return fig


def build_transition_heatmap(matrix_df: pd.DataFrame, title: str) -> go.Figure:
    """Build a row-normalized (%) transition matrix heatmap."""
    fig = go.Figure(
        data=go.Heatmap(
            z=matrix_df.to_numpy(dtype=float),
            x=[str(c) for c in matrix_df.columns],
            y=[str(i) for i in matrix_df.index],
            colorscale="Blues",
            text=[[f"{float(v):.1f}%" for v in row] for row in matrix_df.to_numpy(dtype=float)],
            texttemplate="%{text}",
            hovertemplate="Kaynak: %{y}<br>Hedef: %{x}<br>Oran: %{z:.2f}%<extra></extra>",
        )
    )
    fig.update_layout(
        title=title,
        xaxis_title="Hedef",
        yaxis_title="Kaynak",
        height=340,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
    )
    return fig


def build_segment_el_figure(segment_df: pd.DataFrame) -> go.Figure:
    """Build segment risk bar chart showing expected loss rate (%) and NPL ratio (%)."""
    fig = go.Figure()
    if segment_df.empty:
        fig.update_layout(title="Segment risk verisi bulunamadı")
        return fig

    ordered = segment_df.sort_values("el_rate_pct", ascending=False)
    fig.add_trace(
        go.Bar(
            x=ordered["segment"],
            y=ordered["el_rate_pct"],
            name="EL Oranı (%)",
            marker_color="#38bdf8",
        )
    )
    fig.add_trace(
        go.Bar(
            x=ordered["segment"],
            y=ordered["npl_ratio_pct"],
            name="NPL Oranı (%)",
            marker_color="#ef4444",
        )
    )
    fig.update_layout(
        title="Segment Bazlı EL Oranı (%) ve NPL Oranı (%)",
        barmode="group",
        xaxis_title="Segment",
        yaxis_title="Oran (%)",
        height=360,
        margin={"l": 20, "r": 20, "t": 48, "b": 20},
    )
    return fig


def _format_compact_currency(value: float) -> str:
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f}B"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"
    return f"{value:,.0f}"


def render_dashboard() -> None:
    """Render the interactive Streamlit enterprise risk & KRI dashboard."""
    st.set_page_config(
        page_title="Kurumsal Risk, KRI & Stres Testi Paneli",
        page_icon="🛡️",
        layout="wide",
    )

    ensure_pipeline_data()
    data = load_dashboard_data()

    quarterly_df = data["quarterly_kris"]
    if quarterly_df.empty:
        st.error("Portföy verisi bulunamadı. Lütfen önce ETL boru hattını çalıştırın.")
        return

    all_dates = sorted(quarterly_df["reporting_date"].astype(str).unique().tolist(), reverse=True)

    st.sidebar.title("Risk Kontrol Paneli")
    selected_date = st.sidebar.selectbox("Raporlama Dönemi", options=all_dates, index=0)

    seg_all_df = data["segment_breakdown"]
    available_segments = sorted(seg_all_df["segment"].astype(str).unique().tolist())
    selected_segments = st.sidebar.multiselect(
        "Segment Filtresi",
        options=available_segments,
        default=available_segments,
    )

    selected_scenario = st.sidebar.selectbox(
        "Stres Senaryosu (Segment Tablosu)",
        options=["Severely_Adverse", "Adverse", "Baseline"],
        index=0,
    )

    if st.sidebar.button("Boru Hattını Yeniden Çalıştır", use_container_width=True):
        with st.spinner("ETL, KRI ve Stres Testi çalıştırılıyor..."):
            run_etl(generate_if_missing=True)
            run_kri_monitoring()
            run_stress_test()
        st.rerun()

    st.sidebar.markdown("---")
    st.sidebar.subheader("Otomatik Yönetim Raporu")
    report_ctx: dict[str, Any] = collect_report_context(reporting_date=selected_date)
    st.sidebar.download_button(
        label="Markdown Rapor İndir (.md)",
        data=render_markdown_report(report_ctx),
        file_name=f"executive_risk_report_{selected_date}.md",
        mime="text/markdown",
        use_container_width=True,
    )
    st.sidebar.download_button(
        label="HTML Rapor İndir (.html)",
        data=render_html_report(report_ctx),
        file_name=f"executive_risk_report_{selected_date}.html",
        mime="text/html",
        use_container_width=True,
    )

    # Header
    st.title("Otomatik Kurumsal Risk, Stres Testi & KRI İzleme Paneli")
    st.caption(
        f"Raporlama Dönemi: {selected_date} | "
        "Veri kaynağı: Taşınabilir PostgreSQL/SQLite uyumlu SQL boru hattı"
    )

    # Top KPI cards
    q_row = quarterly_df[quarterly_df["reporting_date"].astype(str) == selected_date].iloc[0]
    kri_date_df = data["kri_history"][
        data["kri_history"]["reporting_date"].astype(str) == selected_date
    ]
    red_n = int((kri_date_df["alert_status"] == "RED").sum())
    amber_n = int((kri_date_df["alert_status"] == "AMBER").sum())
    dq_runs = data["dq_runs"]
    if not dq_runs.empty:
        latest_dq = dq_runs.iloc[0]
        dq_score_str = f"{float(latest_dq['quality_score']):.2f}"
        dq_delta = f"{latest_dq['status']} | {int(latest_dq['quarantined_rows'])} karantina"
    else:
        dq_score_str = "ölçülmedi"
        dq_delta = "koşum yok"

    total_ead_val = float(q_row["total_ead"])
    el_rate_val = float(q_row["el_rate_pct"])
    total_el_val = total_ead_val * (el_rate_val / 100.0)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(
        "Toplam EAD",
        _format_compact_currency(total_ead_val),
        f"{int(q_row['exposure_count'])} pozisyon",
    )
    c2.metric(
        "Beklenen Kayıp (EL)",
        _format_compact_currency(total_el_val),
        f"EL/EAD: {el_rate_val:.2f}%",
    )
    c3.metric("NPL Oranı", f"{float(q_row['npl_ratio_pct']):.2f}%")
    c4.metric("Aktif KRI Alarmları", f"{red_n + amber_n}", f"{red_n} RED / {amber_n} AMBER")
    c5.metric("Veri Kalitesi Skoru", dq_score_str, dq_delta)

    tab_kri, tab_stress, tab_seg, tab_dq, tab_val, tab_adv, tab_cap = st.tabs(
        [
            "KRI Trafik Işığı & Trendler",
            "Stres Testi Simülasyonu",
            "Portföy & Segment Riski",
            "Veri Kalitesi & Karantina",
            "Model Validasyonu & Migrasyon",
            "Ekonomik Sermaye, IFRS 9 & Kök Neden",
            "RWA / RAROC, Limitler & KRI Tahmini",
        ]
    )

    with tab_kri:
        st.subheader(f"Dönem KRI Karnesi ({selected_date})")
        if not kri_date_df.empty:
            st.dataframe(
                kri_date_df[
                    [
                        "kri_code",
                        "kri_name",
                        "kri_value",
                        "green_threshold",
                        "amber_threshold",
                        "red_threshold",
                        "alert_status",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("Bu dönem için KRI kaydı bulunamadı.")

        kri_codes = sorted(data["kri_history"]["kri_code"].astype(str).unique().tolist())
        if kri_codes:
            chosen_kri = st.selectbox("Trend Grafiği için KRI Seçin", options=kri_codes, index=0)
            st.plotly_chart(
                build_kri_trend_figure(data["kri_history"], chosen_kri),
                use_container_width=True,
            )

        st.subheader("Aktif Eşik İhlalleri (Tüm Dönemler)")
        st.dataframe(data["kri_breaches"], use_container_width=True, hide_index=True)

    with tab_stress:
        stress_df = data["stress_summary"]
        stress_date_df = stress_df[stress_df["reporting_date"].astype(str) == selected_date]
        if stress_date_df.empty:
            st.info(
                f"{selected_date} dönemi için stres testi sonucu henüz ölçülmedi. "
                "Son dönem için `python -m src.stress_test` çalıştırılabilir."
            )
        else:
            stress_all_df = stress_date_df[stress_date_df["segment"] == "ALL"]
            col_l, col_r = st.columns(2)
            with col_l:
                st.plotly_chart(
                    build_stress_comparison_figure(stress_all_df),
                    use_container_width=True,
                )
            with col_r:
                st.plotly_chart(
                    build_capital_impact_figure(stress_all_df),
                    use_container_width=True,
                )

            st.subheader(f"{selected_scenario} Senaryosu — Segment Kırılımı")
            seg_stress = stress_date_df[
                (stress_date_df["scenario_name"] == selected_scenario)
                & (stress_date_df["segment"] != "ALL")
                & (stress_date_df["segment"].isin(selected_segments))
            ]
            st.dataframe(seg_stress, use_container_width=True, hide_index=True)

        st.markdown("---")
        st.subheader("Canlı What-If & Ters Stres Testi (Reverse Stress Test)")
        exposures_df = load_exposures_for_date(selected_date)
        if not exposures_df.empty:
            s_col1, s_col2, s_col3, s_col4, s_col5 = st.columns(5)
            pd_mult = s_col1.slider("PD Çarpanı", 1.0, 5.0, 1.65, 0.05)
            lgd_add_pct = s_col2.slider("LGD Ek Şoku (puan)", 0, 30, 8, 1)
            coll_hc_pct = s_col3.slider("Teminat Haircut (%)", 0, 50, 15, 5)
            ead_ccf = s_col4.slider("EAD CCF Şoku", 1.0, 1.25, 1.05, 0.01)
            rho_shift = s_col5.slider("Korelasyon (rho) Kayması", -0.05, 0.15, 0.0, 0.01)

            what_if = run_what_if_scenario(
                portfolio_df=exposures_df,
                pd_multiplier=pd_mult,
                lgd_add_on=lgd_add_pct / 100.0,
                collateral_haircut=coll_hc_pct / 100.0,
                ead_ccf_shock=ead_ccf,
                rho_shift=rho_shift,
            )
            w1, w2, w3, w4 = st.columns(4)
            w1.metric("Özel Senaryo EL", _format_compact_currency(float(what_if["expected_loss"])))
            w2.metric(
                "Özel UL (Vasicek 99.9%)",
                _format_compact_currency(float(what_if["unexpected_loss"])),
            )
            w3.metric("EL Oranı", f"{float(what_if['el_rate']):.2f}%")
            w4.metric("Sermaye Etkisi", f"{float(what_if['capital_impact_ratio']):.2f}%")

            wi_seg_df = what_if["segment_breakdown"]
            st.dataframe(
                wi_seg_df[wi_seg_df["segment"].isin(selected_segments)],
                use_container_width=True,
                hide_index=True,
            )

            target_erosion = st.slider(
                "Ters Stres Testi — Hedef Sermaye Tamponu Erimesi (%)",
                min_value=25,
                max_value=100,
                value=50,
                step=5,
            )
            rev = compute_reverse_stress_test(
                portfolio_df=exposures_df,
                target_capital_erosion_pct=float(target_erosion),
                lgd_add_on=lgd_add_pct / 100.0,
                collateral_haircut=coll_hc_pct / 100.0,
                ead_ccf_shock=ead_ccf,
            )
            if rev["status"] == "SOLVED":
                st.warning(
                    f"Hedef %{target_erosion} sermaye erimesi için gereken minimum PD çarpanı: "
                    f"**{rev['required_pd_multiplier']:.2f}x** "
                    f"(ulaşılan erime: %{rev['achieved_erosion_pct']:.2f}, "
                    f"EL: {_format_compact_currency(float(rev['expected_loss']))})."
                )
            elif rev["status"] == "BREACHED_AT_BASE":
                st.error(
                    f"Seçili LGD/haircut/CCF şoklarıyla `PD=1.0x` iken bile hedef "
                    f"%{target_erosion} aşıldı (erime: %{rev['achieved_erosion_pct']:.2f})."
                )
            else:
                st.info(
                    f"15.0x PD çarpanına kadar %{target_erosion} erimeye ulaşılamadı "
                    f"(maks. erime: %{rev['max_achievable_erosion_pct']:.2f})."
                )

    with tab_seg:
        seg_date_df = seg_all_df[
            (seg_all_df["reporting_date"].astype(str) == selected_date)
            & (seg_all_df["segment"].isin(selected_segments))
        ]
        st.plotly_chart(build_segment_el_figure(seg_date_df), use_container_width=True)
        st.dataframe(seg_date_df, use_container_width=True, hide_index=True)

    with tab_dq:
        if dq_runs.empty:
            st.info("Veri kalitesi koşum kaydı henüz yok.")
        else:
            latest = dq_runs.iloc[0]
            st.subheader(f"Son ETL Kalite Koşumu: {latest['run_id']}")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Toplam Satır", int(latest["total_rows"]))
            m2.metric("Temiz Satır", int(latest["valid_rows"]))
            m3.metric("Karantina", int(latest["quarantined_rows"]))
            m4.metric("Durum", str(latest["status"]))

            latest_issues = data["dq_issues"][data["dq_issues"]["run_id"] == latest["run_id"]]
            st.dataframe(latest_issues, use_container_width=True, hide_index=True)

    with tab_val:
        val = run_model_validation(report_path=None)
        bt = val["pd_backtest"]
        st.subheader(
            f"Model Validasyonu ({val['baseline_date']} → {val['latest_date']})"
        )
        v1, v2, v3, v4 = st.columns(4)
        v1.metric("PD PSI", f"{val['pd_psi']['psi']:.4f}", str(val["pd_psi"]["status"]))
        v2.metric("EAD PSI", f"{val['ead_psi']['psi']:.4f}", str(val["ead_psi"]["status"]))
        v3.metric("Brier Score", f"{bt['brier_score']:.6f}")
        v4.metric("ROC-AUC / Gini", f"{bt['roc_auc']} / {bt['gini']}")

        st.plotly_chart(
            build_transition_heatmap(
                val["stage_transition"],
                f"IFRS 9 Stage Geçiş Matrisi ({val['prev_date']} → {val['latest_date']})",
            ),
            use_container_width=True,
        )
        st.subheader("İç Derece Bazlı PD Backtesting")
        st.dataframe(bt["by_rating"], use_container_width=True, hide_index=True)

    with tab_adv:
        st.subheader("Monte Carlo Ekonomik Sermaye (Gaussian Copula)")
        n_sims = st.slider(
            "Simülasyon Sayısı",
            min_value=1000,
            max_value=10000,
            value=2000,
            step=1000,
        )
        mc = run_monte_carlo_simulation(reporting_date=selected_date, n_simulations=n_sims)
        mc1, mc2, mc3, mc4 = st.columns(4)
        mc1.metric("VaR 99.9%", _format_compact_currency(float(mc["var_999"])))
        mc2.metric("CVaR 97.5%", _format_compact_currency(float(mc["cvar_975"])))
        mc3.metric(
            "Ekonomik Sermaye (99.9%)",
            _format_compact_currency(float(mc["economic_capital_999"])),
        )
        mc4.metric(
            "Yoğunlaşma Ek Yükü",
            _format_compact_currency(float(mc["concentration_addon"])),
            f"Vasicek UL: {_format_compact_currency(float(mc['vasicek_ul']))}",
        )
        st.plotly_chart(build_monte_carlo_histogram(mc), use_container_width=True)

        st.markdown("---")
        st.subheader("IFRS 9 12-Aylık vs Lifetime ECL & Cliff Effect")
        ecl = run_ifrs9_ecl_analysis(reporting_date=selected_date, cliff_migration_share=0.20)
        e1, e2, e3, e4 = st.columns(4)
        e1.metric("12m ECL", _format_compact_currency(float(ecl["total_ecl_12m"])))
        e2.metric("Lifetime ECL", _format_compact_currency(float(ecl["total_ecl_lifetime"])))
        e3.metric("Aktif IFRS 9 ECL", _format_compact_currency(float(ecl["total_ifrs9_ecl"])))
        e4.metric(
            "Cliff Effect (%20 Göç)",
            _format_compact_currency(float(ecl["cliff_uplift_amount"])),
            f"+{float(ecl['cliff_uplift_pct']):.2f}%",
        )
        st.dataframe(ecl["by_stage"], use_container_width=True, hide_index=True)

        st.markdown("---")
        st.subheader("KRI / EL Kök Neden Ayrıştırması (Attribution)")
        if len(all_dates) >= 2:
            attr = run_attribution_analysis()
            st.plotly_chart(build_attribution_waterfall(attr), use_container_width=True)
            for bullet in attr["narrative"]:
                st.markdown(f"- {bullet}")
        else:
            st.info("Kök neden analizi için en az 2 raporlama dönemi gereklidir.")

    with tab_cap:
        st.subheader("Basel III RWA, CET1 & RAROC / EVA")
        raroc = run_raroc_analysis(reporting_date=selected_date)
        r1, r2, r3, r4 = st.columns(4)
        r1.metric(
            "Toplam RWA",
            _format_compact_currency(float(raroc["total_rwa"])),
            f"Yoğunluk: {float(raroc['rwa_density_pct']):.1f}%",
        )
        r2.metric("CET1 Oranı", f"{float(raroc['cet1_ratio_pct']):.2f}%")
        r3.metric(
            "Portföy RAROC",
            f"{float(raroc['portfolio_raroc_pct']):.2f}%",
            f"Hurdle: {float(raroc['hurdle_rate_pct']):.0f}%",
        )
        r4.metric("Toplam EVA", _format_compact_currency(float(raroc["total_eva"])))
        st.plotly_chart(
            build_raroc_figure(raroc["by_segment"], float(raroc["hurdle_rate_pct"])),
            use_container_width=True,
        )
        st.dataframe(raroc["by_segment"], use_container_width=True, hide_index=True)

        st.markdown("---")
        st.subheader("Konsantrasyon (HHI) & Basel LEX Limit İzleme")
        conc = run_concentration_analysis(reporting_date=selected_date)
        h1, h2, h3, h4 = st.columns(4)
        h1.metric("Müşteri HHI", f"{conc['obligor_hhi']:.0f}", str(conc["obligor_hhi_status"]))
        h2.metric("Sektör HHI", f"{conc['sector_hhi']:.0f}", str(conc["sector_hhi_status"]))
        h3.metric("Bölge HHI", f"{conc['region_hhi']:.0f}", str(conc["region_hhi_status"]))
        h4.metric("Limit İhlal / Uyarı", f"{conc['breach_count']} / {conc['warn_count']}")
        st.dataframe(conc["sector_limits"], use_container_width=True, hide_index=True)

        st.markdown("---")
        st.subheader("KRI Erken Uyarı Tahmini (Holt Çift Üstel Düzleştirme)")
        fc = run_kri_forecasting(horizon=2)
        fc_codes = sorted({str(r["kri_code"]) for r in fc["forecasts"]})
        if fc_codes:
            sel_fc_kri = st.selectbox("Tahmin Grafiği için KRI", options=fc_codes, index=0)
            st.plotly_chart(
                build_kri_forecast_figure(data["kri_history"], fc["forecasts"], sel_fc_kri),
                use_container_width=True,
            )
            st.dataframe(pd.DataFrame(fc["forecasts"]), use_container_width=True, hide_index=True)
        else:
            st.info("KRI tahmini için en az 3 çeyrek geçmiş gereklidir.")


if __name__ == "__main__":
    render_dashboard()
