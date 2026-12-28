"""Tests for automated Markdown and standalone HTML executive risk reports."""

from __future__ import annotations

from pathlib import Path

from src.etl import run_etl
from src.kri_engine import run_kri_monitoring
from src.report_generator import generate_reports
from src.stress_test import run_stress_test


def test_generate_reports_end_to_end(tmp_path: Path, tmp_db_url: str) -> None:
    run_etl(
        input_csv=tmp_path / "raw.csv",
        force_generate=True,
        database_url=tmp_db_url,
        quarantine_path=tmp_path / "quarantine.csv",
        report_path=tmp_path / "dq.md",
        seed=42,
        inject_anomalies=True,
        per_period=60,
    )
    run_kri_monitoring(database_url=tmp_db_url)
    stress = run_stress_test(database_url=tmp_db_url, report_path=tmp_path / "p2.md")

    result = generate_reports(
        database_url=tmp_db_url,
        output_dir=tmp_path / "out",
        basename="exec_report",
    )
    md_path = Path(result["markdown_path"])
    html_path = Path(result["html_path"])
    assert md_path.exists()
    assert html_path.exists()
    assert result["stress_scenarios_count"] == 3

    md_text = md_path.read_text(encoding="utf-8")
    html_text = html_path.read_text(encoding="utf-8")
    baseline_el = next(
        s["expected_loss"] for s in stress["scenarios"] if s["scenario_name"] == "Baseline"
    )
    assert f"{baseline_el:,.2f}" in md_text
    assert f"{baseline_el:,.2f}" in html_text
    for marker in ("KRI_NPL_RATIO", "Baseline", "Adverse", "Severely_Adverse"):
        assert marker in md_text
        assert marker in html_text


def test_generate_reports_marks_missing_stress_as_unmeasured(
    tmp_path: Path,
    tmp_db_url: str,
) -> None:
    run_etl(
        input_csv=tmp_path / "raw.csv",
        force_generate=True,
        database_url=tmp_db_url,
        quarantine_path=tmp_path / "quarantine.csv",
        report_path=tmp_path / "dq.md",
        seed=42,
        inject_anomalies=False,
        per_period=40,
    )
    run_kri_monitoring(database_url=tmp_db_url)

    result = generate_reports(
        database_url=tmp_db_url,
        output_dir=tmp_path / "out",
        basename="exec_no_stress",
    )
    assert result["stress_scenarios_count"] == 0
    md_text = Path(result["markdown_path"]).read_text(encoding="utf-8")
    html_text = Path(result["html_path"]).read_text(encoding="utf-8")
    assert "ölçülmedi" in md_text
    assert "ölçülmedi" in html_text
