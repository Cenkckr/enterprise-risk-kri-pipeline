"""Automated periodic executive risk report generator (Markdown & standalone HTML)."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from jinja2 import Environment

from src.config import DEFAULT_EXEC_REPORT_DIR, SQL_KRI_QUERIES_PATH, get_database_url
from src.db import create_db_engine, init_schema, load_named_sql_queries, query_dataframe

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Kurumsal Risk, KRI ve Stres Testi Raporu — {{ meta.reporting_date }}</title>
  <style>
    :root {
      --bg: #0f172a;
      --card: #1e293b;
      --border: #334155;
      --text: #e2e8f0;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --green: #22c55e;
      --amber: #f59e0b;
      --red: #ef4444;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 28px;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      line-height: 1.5;
    }
    .container { max-width: 1180px; margin: 0 auto; }
    header {
      border-bottom: 1px solid var(--border);
      padding-bottom: 16px;
      margin-bottom: 24px;
    }
    h1 { margin: 0 0 6px 0; font-size: 1.7rem; color: #f8fafc; }
    h2 { margin: 28px 0 12px 0; font-size: 1.2rem; color: var(--accent); }
    .meta { color: var(--muted); font-size: 0.9rem; }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 14px;
      margin-bottom: 24px;
    }
    .kpi-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px;
    }
    .kpi-label { font-size: 0.8rem; color: var(--muted); text-transform: uppercase; }
    .kpi-value { font-size: 1.45rem; font-weight: 700; margin-top: 6px; color: #f8fafc; }
    .kpi-sub { font-size: 0.82rem; color: var(--muted); margin-top: 4px; }
    table {
      width: 100%;
      border-collapse: collapse;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
      font-size: 0.9rem;
    }
    th, td {
      padding: 10px 12px;
      border-bottom: 1px solid var(--border);
      text-align: left;
    }
    th { background: #162033; color: #cbd5e1; font-weight: 600; }
    td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
    tr:last-child td { border-bottom: none; }
    .badge {
      display: inline-block;
      padding: 2px 9px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 700;
      letter-spacing: 0.02em;
    }
    .badge-GREEN, .badge-PASS { background: rgba(34, 197, 94, 0.18); color: #86efac; }
    .badge-AMBER, .badge-WARN { background: rgba(245, 158, 11, 0.20); color: #fde68a; }
    .badge-RED, .badge-FAIL { background: rgba(239, 68, 68, 0.20); color: #fca5a5; }
    .badge-INFO { background: rgba(56, 189, 248, 0.18); color: #7dd3fc; }
    .notice {
      background: var(--card);
      border: 1px dashed var(--border);
      border-radius: 8px;
      padding: 14px 16px;
      color: var(--muted);
    }
    footer {
      margin-top: 32px;
      padding-top: 14px;
      border-top: 1px solid var(--border);
      color: var(--muted);
      font-size: 0.82rem;
    }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>Kurumsal Risk, KRI ve Stres Testi Yönetim Raporu</h1>
      <div class="meta">
        Raporlama Dönemi: <strong>{{ meta.reporting_date }}</strong> &middot;
        Üretim Zamanı (UTC): <strong>{{ meta.generated_at }}</strong> &middot;
        Kaynak: Otomatik SQL / Python Boru Hattı
      </div>
    </header>

    <h2>1. Yönetici Özeti</h2>
    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Toplam EAD</div>
        <div class="kpi-value">{{ portfolio.total_ead_fmt }}</div>
        <div class="kpi-sub">{{ portfolio.exposure_count }} aktif pozisyon</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Beklenen Kayıp (EL)</div>
        <div class="kpi-value">{{ portfolio.total_el_fmt }}</div>
        <div class="kpi-sub">EL / EAD: {{ portfolio.el_rate_pct_fmt }}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">NPL / Temerrüt Oranı</div>
        <div class="kpi-value">{{ portfolio.npl_ratio_pct_fmt }}</div>
        <div class="kpi-sub">Ağ. PD: {{ portfolio.weighted_pd_pct_fmt }}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">KRI Alarm Dağılımı</div>
        <div class="kpi-value">
          {{ kri.red_count }}R / {{ kri.amber_count }}A / {{ kri.green_count }}G
        </div>
        <div class="kpi-sub">Dönem aktif ihlal: {{ breaches.latest_count }}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Veri Kalitesi Skoru</div>
        {% if dq.available %}
          <div class="kpi-value">{{ "%.2f"|format(dq.quality_score) }}</div>
          <div class="kpi-sub">
            <span class="badge badge-{{ dq.status }}">{{ dq.status }}</span>
            &middot; {{ dq.quarantined_rows }} karantina
          </div>
        {% else %}
          <div class="kpi-value">ölçülmedi</div>
          <div class="kpi-sub">Veri kalite koşumu bulunamadı</div>
        {% endif %}
      </div>
    </div>

    <h2>2. KRI Trafik Işığı Karnesi ve Çeyreklik Trend</h2>
    {% if kri.rows %}
    <table>
      <thead>
        <tr>
          <th>KRI Kodu</th>
          <th>Gösterge</th>
          <th class="num">Değer</th>
          <th class="num">Önceki Dönem</th>
          <th class="num">QoQ Değişim</th>
          <th class="num">Yeşil / Sarı / Kırmızı</th>
          <th>Durum</th>
        </tr>
      </thead>
      <tbody>
        {% for row in kri.rows %}
        <tr>
          <td><code>{{ row.kri_code }}</code></td>
          <td>{{ row.kri_name }}</td>
          <td class="num">{{ "%.2f"|format(row.kri_value) }}</td>
          <td class="num">{{ row.prev_value_fmt }}</td>
          <td class="num">{{ row.qoq_change_fmt }}</td>
          <td class="num">{{ row.thresholds_fmt }}</td>
          <td><span class="badge badge-{{ row.alert_status }}">{{ row.alert_status }}</span></td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% else %}
    <div class="notice">Bu dönem için KRI kaydı: <strong>ölçülmedi</strong>.</div>
    {% endif %}

    <h2>3. Aktif KRI Eşik İhlalleri ({{ meta.reporting_date }})</h2>
    {% if breaches.rows %}
    <p class="meta">
      Seçili dönemde {{ breaches.latest_count }} aktif ihlal;
      tüm dönemler toplamı {{ breaches.total_historical }} ihlal.
    </p>
    <table>
      <thead>
        <tr>
          <th>KRI Kodu</th>
          <th>Gösterge</th>
          <th class="num">Değer</th>
          <th>Yön</th>
          <th>Durum</th>
        </tr>
      </thead>
      <tbody>
        {% for b in breaches.rows %}
        <tr>
          <td><code>{{ b.kri_code }}</code></td>
          <td>{{ b.kri_name }}</td>
          <td class="num">{{ "%.2f"|format(b.kri_value) }}</td>
          <td>{{ b.direction }}</td>
          <td><span class="badge badge-{{ b.alert_status }}">{{ b.alert_status }}</span></td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% else %}
    <div class="notice">Seçili dönemde aktif KRI eşik ihlali bulunmamaktadır.</div>
    {% endif %}

    <h2>4. Stres Testi Sonuçları (Portföy Geneli — <code>ALL</code>)</h2>
    {% if stress_all %}
    <table>
      <thead>
        <tr>
          <th>Senaryo</th>
          <th class="num">Toplam EAD</th>
          <th class="num">Ağ. PD (%)</th>
          <th class="num">Ağ. LGD (%)</th>
          <th class="num">EL</th>
          <th class="num">UL (99.9%)</th>
          <th class="num">EL Oranı (%)</th>
          <th class="num">Sermaye Etkisi (%)</th>
          <th class="num">Baz'a Göre Ek EL</th>
        </tr>
      </thead>
      <tbody>
        {% for s in stress_all %}
        <tr>
          <td><strong>{{ s.scenario_name }}</strong></td>
          <td class="num">{{ "{:,.2f}".format(s.total_ead) }}</td>
          <td class="num">{{ "%.2f"|format(s.stressed_pd_avg * 100) }}</td>
          <td class="num">{{ "%.2f"|format(s.stressed_lgd_avg * 100) }}</td>
          <td class="num">{{ "{:,.2f}".format(s.expected_loss) }}</td>
          <td class="num">{{ "{:,.2f}".format(s.unexpected_loss) }}</td>
          <td class="num">{{ "%.2f"|format(s.el_rate) }}</td>
          <td class="num">{{ "%.2f"|format(s.capital_impact_ratio) }}</td>
          <td class="num">{{ "{:,.2f}".format(s.incremental_el_vs_baseline) }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% else %}
    <div class="notice">Stres testi sonuçları: <strong>ölçülmedi</strong>.</div>
    {% endif %}

    <h2>5. Segment Risk Kırılımı ({{ meta.reporting_date }})</h2>
    {% if segment_breakdown %}
    <table>
      <thead>
        <tr>
          <th>Segment</th>
          <th class="num">Pozisyon</th>
          <th class="num">Toplam EAD</th>
          <th class="num">Ağ. PD (%)</th>
          <th class="num">Ağ. LGD (%)</th>
          <th class="num">EL</th>
          <th class="num">EL Oranı (%)</th>
          <th class="num">NPL (%)</th>
        </tr>
      </thead>
      <tbody>
        {% for seg in segment_breakdown %}
        <tr>
          <td><strong>{{ seg.segment }}</strong></td>
          <td class="num">{{ seg.exposure_count }}</td>
          <td class="num">{{ "{:,.2f}".format(seg.total_ead) }}</td>
          <td class="num">{{ "%.2f"|format(seg.weighted_pd * 100) }}</td>
          <td class="num">{{ "%.2f"|format(seg.weighted_lgd * 100) }}</td>
          <td class="num">{{ "{:,.2f}".format(seg.total_expected_loss) }}</td>
          <td class="num">{{ "%.2f"|format(seg.el_rate_pct) }}</td>
          <td class="num">{{ "%.2f"|format(seg.npl_ratio_pct) }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% else %}
    <div class="notice">Segment risk kırılımı: <strong>ölçülmedi</strong>.</div>
    {% endif %}

    <h2>6. Veri Kalitesi ve Karantina Özeti</h2>
    {% if dq.available %}
    <p class="meta">
      Son ETL Çalışması: <code>{{ dq.run_id }}</code> ({{ dq.run_timestamp }}) &middot;
      Toplam: <strong>{{ dq.total_rows }}</strong> &middot;
      Temiz: <strong>{{ dq.valid_rows }}</strong> &middot;
      Karantina: <strong>{{ dq.quarantined_rows }}</strong> &middot;
      Skor: <strong>{{ "%.2f"|format(dq.quality_score) }}</strong>
      <span class="badge badge-{{ dq.status }}">{{ dq.status }}</span>
    </p>
    {% if dq.issues %}
    <table>
      <thead>
        <tr>
          <th>Kontrol Tipi</th>
          <th>Önem</th>
          <th>Kolon</th>
          <th class="num">Etkilenen Satır</th>
          <th>Açıklama</th>
        </tr>
      </thead>
      <tbody>
        {% for iss in dq.issues %}
        <tr>
          <td><code>{{ iss.check_type }}</code></td>
          <td><span class="badge badge-{{ iss.severity }}">{{ iss.severity }}</span></td>
          <td><code>{{ iss.column_name }}</code></td>
          <td class="num">{{ iss.affected_rows }}</td>
          <td>{{ iss.description }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% endif %}
    {% else %}
    <div class="notice">Veri kalite ve karantina özeti: <strong>ölçülmedi</strong>.</div>
    {% endif %}

    <footer>
      Otomatik Kurumsal Risk, Stres Testi ve KRI İzleme Boru Hattı — Tüm metrikler doğrudan
      veritabanı sorgularından üretilmiştir; ölçülmemiş değerler "ölçülmedi" olarak belirtilir.
    </footer>
  </div>
</body>
</html>
"""


def _safe_fmt(value: Any, decimals: int = 2) -> str:
    if value is None or pd.isna(value):
        return "ölçülmedi"
    return f"{float(value):.{decimals}f}"


def collect_report_context(
    database_url: str | None = None,
    reporting_date: str | None = None,
) -> dict[str, Any]:
    """Collect live risk, KRI, stress test, and data quality context from the database."""
    resolved_db_url = get_database_url(database_url)
    generated_at = datetime.now(UTC).isoformat(timespec="seconds")
    queries = load_named_sql_queries(SQL_KRI_QUERIES_PATH)

    engine = create_db_engine(resolved_db_url)
    try:
        init_schema(engine)
        if reporting_date is None:
            max_df = query_dataframe(
                engine,
                "SELECT MAX(reporting_date) AS max_date FROM portfolio_exposures",
            )
            max_date = max_df.iloc[0]["max_date"]
            if max_date is None or pd.isna(max_date):
                raise ValueError("portfolio_exposures is empty; run ETL before generating reports.")
            target_date = str(max_date)
        else:
            target_date = reporting_date

        port_df = query_dataframe(
            engine,
            """
            SELECT
                COUNT(*) AS exposure_count,
                SUM(ead) AS total_ead,
                SUM(pd * ead) / SUM(ead) AS weighted_pd,
                SUM(lgd * ead) / SUM(ead) AS weighted_lgd,
                SUM(expected_loss) AS total_el,
                100.0 * SUM(expected_loss) / SUM(ead) AS el_rate_pct,
                100.0 * SUM(CASE WHEN is_default = 1 THEN ead ELSE 0.0 END) / SUM(ead)
                    AS npl_ratio_pct
            FROM portfolio_exposures
            WHERE reporting_date = :rdate
            """,
            {"rdate": target_date},
        )
        if port_df.empty or pd.isna(port_df.iloc[0]["total_ead"]):
            raise ValueError(f"No portfolio exposures found for reporting_date={target_date}")

        p_row = port_df.iloc[0]
        portfolio_summary: dict[str, Any] = {
            "exposure_count": int(p_row["exposure_count"]),
            "total_ead": float(p_row["total_ead"]),
            "total_ead_fmt": f"{float(p_row['total_ead']):,.2f}",
            "weighted_pd_pct": float(p_row["weighted_pd"]) * 100.0,
            "weighted_pd_pct_fmt": f"{float(p_row['weighted_pd']) * 100.0:.2f}%",
            "weighted_lgd_pct": float(p_row["weighted_lgd"]) * 100.0,
            "weighted_lgd_pct_fmt": f"{float(p_row['weighted_lgd']) * 100.0:.2f}%",
            "total_el": float(p_row["total_el"]),
            "total_el_fmt": f"{float(p_row['total_el']):,.2f}",
            "el_rate_pct": float(p_row["el_rate_pct"]),
            "el_rate_pct_fmt": f"{float(p_row['el_rate_pct']):.2f}%",
            "npl_ratio_pct": float(p_row["npl_ratio_pct"]),
            "npl_ratio_pct_fmt": f"{float(p_row['npl_ratio_pct']):.2f}%",
        }

        kri_history_df = query_dataframe(
            engine,
            """
            SELECT kri_code, kri_name, kri_value, green_threshold,
                   amber_threshold, red_threshold, direction, alert_status
            FROM kri_history
            WHERE reporting_date = :rdate
            ORDER BY kri_code ASC
            """,
            {"rdate": target_date},
        )
        trends_df = query_dataframe(engine, queries["kri_period_trends"])
        trends_target = (
            trends_df[trends_df["reporting_date"].astype(str) == target_date]
            if not trends_df.empty
            else pd.DataFrame()
        )
        trend_map: dict[str, dict[str, Any]] = {}
        for _, trow in trends_target.iterrows():
            trend_map[str(trow["kri_code"])] = {
                "prev_kri_value": trow["prev_kri_value"],
                "qoq_change": trow["qoq_change"],
                "prev_alert_status": trow["prev_alert_status"],
            }

        kri_rows: list[dict[str, Any]] = []
        status_counts = {"GREEN": 0, "AMBER": 0, "RED": 0}
        for _, krow in kri_history_df.iterrows():
            code = str(krow["kri_code"])
            status = str(krow["alert_status"])
            status_counts[status] = status_counts.get(status, 0) + 1
            tinfo = trend_map.get(code, {})
            prev_val = tinfo.get("prev_kri_value")
            qoq = tinfo.get("qoq_change")
            qoq_str = (
                f"{float(qoq):+.2f}" if qoq is not None and not pd.isna(qoq) else "ölçülmedi"
            )
            kri_rows.append(
                {
                    "kri_code": code,
                    "kri_name": str(krow["kri_name"]),
                    "kri_value": float(krow["kri_value"]),
                    "prev_value_fmt": _safe_fmt(prev_val),
                    "qoq_change_fmt": qoq_str,
                    "thresholds_fmt": (
                        f"{float(krow['green_threshold']):.1f} / "
                        f"{float(krow['amber_threshold']):.1f} / "
                        f"{float(krow['red_threshold']):.1f}"
                    ),
                    "alert_status": status,
                }
            )

        breaches_df = query_dataframe(engine, queries["kri_threshold_breaches"])
        breaches_target = (
            breaches_df[breaches_df["reporting_date"].astype(str) == target_date]
            if not breaches_df.empty
            else pd.DataFrame()
        )
        breach_rows: list[dict[str, Any]] = [
            {str(k): v for k, v in rec.items()}
            for rec in breaches_target.to_dict(orient="records")
        ]

        stress_df = query_dataframe(engine, queries["stress_scenario_summary"])
        stress_target = (
            stress_df[stress_df["reporting_date"].astype(str) == target_date]
            if not stress_df.empty
            else pd.DataFrame()
        )
        stress_all: list[dict[str, Any]] = []
        stress_segments: list[dict[str, Any]] = []
        if not stress_target.empty:
            all_df = stress_target[stress_target["segment"] == "ALL"]
            seg_df = stress_target[
                (stress_target["scenario_name"] == "Severely_Adverse")
                & (stress_target["segment"] != "ALL")
            ]
            stress_all = [
                {str(k): v for k, v in rec.items()} for rec in all_df.to_dict(orient="records")
            ]
            stress_segments = [
                {str(k): v for k, v in rec.items()} for rec in seg_df.to_dict(orient="records")
            ]

        seg_breakdown_df = query_dataframe(engine, queries["segment_risk_breakdown"])
        seg_target = (
            seg_breakdown_df[seg_breakdown_df["reporting_date"].astype(str) == target_date]
            if not seg_breakdown_df.empty
            else pd.DataFrame()
        )
        segment_breakdown: list[dict[str, Any]] = [
            {str(k): v for k, v in rec.items()} for rec in seg_target.to_dict(orient="records")
        ]

        dq_run_df = query_dataframe(
            engine,
            """
            SELECT run_id, run_timestamp, source_file, total_rows, valid_rows,
                   quarantined_rows, missing_value_count, outlier_count,
                   schema_violation_count, consistency_violation_count,
                   quality_score, status
            FROM data_quality_runs
            ORDER BY run_timestamp DESC
            LIMIT 1
            """,
        )
        dq_summary: dict[str, Any]
        if dq_run_df.empty:
            dq_summary = {"available": False, "issues": []}
        else:
            drow = dq_run_df.iloc[0]
            issues_df = query_dataframe(
                engine,
                """
                SELECT check_type, severity, column_name, affected_rows, description
                FROM data_quality_issues
                WHERE run_id = :rid
                ORDER BY
                    CASE severity WHEN 'ERROR' THEN 1 WHEN 'WARN' THEN 2 ELSE 3 END ASC,
                    affected_rows DESC
                """,
                {"rid": str(drow["run_id"])},
            )
            dq_summary = {
                "available": True,
                "run_id": str(drow["run_id"]),
                "run_timestamp": str(drow["run_timestamp"]),
                "source_file": str(drow["source_file"]),
                "total_rows": int(drow["total_rows"]),
                "valid_rows": int(drow["valid_rows"]),
                "quarantined_rows": int(drow["quarantined_rows"]),
                "quality_score": float(drow["quality_score"]),
                "status": str(drow["status"]),
                "issues": [
                    {str(k): v for k, v in rec.items()}
                    for rec in issues_df.to_dict(orient="records")
                ],
            }
    finally:
        engine.dispose()

    return {
        "meta": {"reporting_date": target_date, "generated_at": generated_at},
        "portfolio": portfolio_summary,
        "kri": {
            "green_count": status_counts["GREEN"],
            "amber_count": status_counts["AMBER"],
            "red_count": status_counts["RED"],
            "rows": kri_rows,
        },
        "breaches": {
            "latest_count": len(breach_rows),
            "total_historical": int(len(breaches_df)),
            "rows": breach_rows,
        },
        "stress_all": stress_all,
        "stress_segments": stress_segments,
        "segment_breakdown": segment_breakdown,
        "dq": dq_summary,
    }


def render_markdown_report(context: dict[str, Any]) -> str:
    """Render an executive risk report in Markdown strictly from measured context values."""
    meta = context["meta"]
    portfolio = context["portfolio"]
    kri = context["kri"]
    breaches = context["breaches"]
    stress_all = context["stress_all"]
    stress_segments = context["stress_segments"]
    seg_breakdown = context["segment_breakdown"]
    dq = context["dq"]

    dq_headline = (
        f"**{dq['quality_score']:.2f} ({dq['status']})** — {dq['quarantined_rows']} karantina"
        if dq["available"]
        else "**ölçülmedi**"
    )

    lines = [
        f"# Kurumsal Risk, KRI ve Stres Testi Yönetim Raporu ({meta['reporting_date']})",
        "",
        f"- **Raporlama Dönemi:** `{meta['reporting_date']}`",
        f"- **Üretim Zamanı (UTC):** `{meta['generated_at']}`",
        "",
        "## 1. Yönetici Özeti",
        "",
        "| Metrik | Değer |",
        "| --- | --- |",
        f"| Toplam EAD | {portfolio['total_ead_fmt']} ({portfolio['exposure_count']} pozisyon) |",
        f"| Beklenen Kayıp (EL) | {portfolio['total_el_fmt']} ({portfolio['el_rate_pct_fmt']}) |",
        f"| NPL / Temerrüt Oranı | {portfolio['npl_ratio_pct_fmt']} |",
        (
            f"| Ağırlıklı PD / LGD | {portfolio['weighted_pd_pct_fmt']} / "
            f"{portfolio['weighted_lgd_pct_fmt']} |"
        ),
        (
            f"| KRI Alarm Dağılımı | {kri['red_count']} RED / "
            f"{kri['amber_count']} AMBER / {kri['green_count']} GREEN |"
        ),
        (
            f"| Dönem Aktif İhlal / Tarihsel | {breaches['latest_count']} / "
            f"{breaches['total_historical']} |"
        ),
        f"| Veri Kalitesi Skoru | {dq_headline} |",
        "",
        "## 2. KRI Trafik Işığı Karnesi ve Çeyreklik Trend",
        "",
    ]

    if kri["rows"]:
        lines.extend(
            [
                "| KRI Kodu | Gösterge | Değer | Önceki | QoQ | Eşik (G/A/R) | Durum |",
                "| --- | --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for r in kri["rows"]:
            lines.append(
                f"| `{r['kri_code']}` | {r['kri_name']} | {r['kri_value']:.2f} | "
                f"{r['prev_value_fmt']} | {r['qoq_change_fmt']} | {r['thresholds_fmt']} | "
                f"**{r['alert_status']}** |"
            )
    else:
        lines.append("Bu dönem için KRI göstergeleri: **ölçülmedi**.")

    lines.extend(["", "## 3. Aktif KRI Eşik İhlalleri", ""])
    if breaches["rows"]:
        lines.extend(
            [
                "| KRI Kodu | Gösterge | Değer | Yön | Durum |",
                "| --- | --- | ---: | --- | --- |",
            ]
        )
        for b in breaches["rows"]:
            lines.append(
                f"| `{b['kri_code']}` | {b['kri_name']} | {float(b['kri_value']):.2f} | "
                f"`{b['direction']}` | **{b['alert_status']}** |"
            )
    else:
        lines.append("Bu dönemde aktif KRI eşik ihlali bulunmamaktadır.")

    lines.extend(["", "## 4. Stres Testi Sonuçları (Portföy Geneli — `ALL`)", ""])
    if stress_all:
        lines.extend(
            [
                (
                    "| Senaryo | Toplam EAD | Ağ. PD (%) | Ağ. LGD (%) | EL | UL (99.9%) | "
                    "EL Oranı (%) | Sermaye Etkisi (%) | Baz'a Göre Ek EL |"
                ),
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for s in stress_all:
            lines.append(
                f"| `{s['scenario_name']}` | {float(s['total_ead']):,.2f} | "
                f"{float(s['stressed_pd_avg']) * 100.0:.2f} | "
                f"{float(s['stressed_lgd_avg']) * 100.0:.2f} | "
                f"{float(s['expected_loss']):,.2f} | {float(s['unexpected_loss']):,.2f} | "
                f"{float(s['el_rate']):.2f} | {float(s['capital_impact_ratio']):.2f} | "
                f"{float(s['incremental_el_vs_baseline']):,.2f} |"
            )
    else:
        lines.append("Stres testi sonuçları: **ölçülmedi**.")

    if stress_segments:
        lines.extend(
            [
                "",
                "### Aşırı Olumsuz (`Severely_Adverse`) Segment Kırılımı",
                "",
                "| Segment | Toplam EAD | EL | UL (99.9%) | EL Oranı (%) | Sermaye Etkisi (%) |",
                "| --- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for seg in stress_segments:
            lines.append(
                f"| `{seg['segment']}` | {float(seg['total_ead']):,.2f} | "
                f"{float(seg['expected_loss']):,.2f} | {float(seg['unexpected_loss']):,.2f} | "
                f"{float(seg['el_rate']):.2f} | {float(seg['capital_impact_ratio']):.2f} |"
            )

    lines.extend(["", "## 5. Segment Risk Kırılımı", ""])
    if seg_breakdown:
        lines.extend(
            [
                (
                    "| Segment | Pozisyon | Toplam EAD | Ağ. PD (%) | Ağ. LGD (%) | "
                    "EL | EL Oranı (%) | NPL (%) |"
                ),
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for s in seg_breakdown:
            lines.append(
                f"| `{s['segment']}` | {int(s['exposure_count'])} | "
                f"{float(s['total_ead']):,.2f} | {float(s['weighted_pd']) * 100.0:.2f} | "
                f"{float(s['weighted_lgd']) * 100.0:.2f} | "
                f"{float(s['total_expected_loss']):,.2f} | {float(s['el_rate_pct']):.2f} | "
                f"{float(s['npl_ratio_pct']):.2f} |"
            )
    else:
        lines.append("Segment risk kırılımı: **ölçülmedi**.")

    lines.extend(["", "## 6. Veri Kalitesi ve Karantina Özeti", ""])
    if dq["available"]:
        lines.extend(
            [
                f"- **Son ETL Çalışması:** `{dq['run_id']}` (`{dq['run_timestamp']}`)",
                (
                    f"- **Satır Dağılımı:** Toplam {dq['total_rows']} | "
                    f"Temiz {dq['valid_rows']} | Karantina {dq['quarantined_rows']}"
                ),
                f"- **Kalite Skoru / Durum:** **{dq['quality_score']:.2f}** (`{dq['status']}`)",
                "",
            ]
        )
        if dq["issues"]:
            lines.extend(
                [
                    "| Kontrol Tipi | Önem | Kolon | Etkilenen Satır | Açıklama |",
                    "| --- | --- | --- | ---: | --- |",
                ]
            )
            for iss in dq["issues"]:
                lines.append(
                    f"| `{iss['check_type']}` | `{iss['severity']}` | `{iss['column_name']}` | "
                    f"{int(iss['affected_rows'])} | {iss['description']} |"
                )
    else:
        lines.append("Veri kalitesi ve karantina özeti: **ölçülmedi**.")

    lines.append("")
    return "\n".join(lines)


def render_html_report(context: dict[str, Any]) -> str:
    """Render a standalone HTML executive risk report without external CDN dependencies."""
    env = Environment(autoescape=True)
    template = env.from_string(_HTML_TEMPLATE)
    return template.render(**context)


def generate_reports(
    database_url: str | None = None,
    reporting_date: str | None = None,
    output_dir: Path = DEFAULT_EXEC_REPORT_DIR,
    basename: str = "executive_risk_report",
) -> dict[str, Any]:
    """Generate both Markdown and standalone HTML executive reports."""
    context = collect_report_context(database_url=database_url, reporting_date=reporting_date)
    md_text = render_markdown_report(context)
    html_text = render_html_report(context)

    output_dir.mkdir(parents=True, exist_ok=True)
    md_path = output_dir / f"{basename}.md"
    html_path = output_dir / f"{basename}.html"
    md_path.write_text(md_text, encoding="utf-8")
    html_path.write_text(html_text, encoding="utf-8")

    return {
        "reporting_date": context["meta"]["reporting_date"],
        "markdown_path": str(md_path),
        "html_path": str(html_path),
        "red_count": context["kri"]["red_count"],
        "amber_count": context["kri"]["amber_count"],
        "green_count": context["kri"]["green_count"],
        "stress_scenarios_count": len(context["stress_all"]),
        "dq_status": context["dq"]["status"] if context["dq"]["available"] else "ölçülmedi",
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate automated periodic Markdown and HTML executive risk reports."
    )
    parser.add_argument("--reporting-date", type=str, default=None)
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_EXEC_REPORT_DIR)
    parser.add_argument("--basename", type=str, default="executive_risk_report")
    args = parser.parse_args()

    result = generate_reports(
        database_url=args.db_url,
        reporting_date=args.reporting_date,
        output_dir=args.output_dir,
        basename=args.basename,
    )
    print("=== Phase 3 Report Generator Summary ===")
    for key in (
        "reporting_date",
        "markdown_path",
        "html_path",
        "red_count",
        "amber_count",
        "green_count",
        "stress_scenarios_count",
        "dq_status",
    ):
        print(f"{key}: {result[key]}")


if __name__ == "__main__":
    main()
