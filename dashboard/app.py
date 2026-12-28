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

from src.config import SQL_KRI_QUERIES_PATH, get_database_url  # noqa: E402
from src.db import (  # noqa: E402
    create_db_engine,
    init_schema,
    load_named_sql_queries,
    query_dataframe,
)
from src.etl import run_etl  # noqa: E402
from src.kri_engine import run_kri_monitoring  # noqa: E402
from src.model_validation import run_model_validation  # noqa: E402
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

    tab_kri, tab_stress, tab_seg, tab_dq, tab_val = st.tabs(
        [
            "KRI Trafik Işığı & Trendler",
            "Stres Testi Simülasyonu",
            "Portföy & Segment Riski",
            "Veri Kalitesi & Karantina",
            "Model Validasyonu & Migrasyon",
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


if __name__ == "__main__":
    render_dashboard()
