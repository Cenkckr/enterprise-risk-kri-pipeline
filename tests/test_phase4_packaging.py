"""Phase 4 tests for full pipeline runner, Docker packaging contracts, and README."""

from __future__ import annotations

import re
from pathlib import Path

from src.config import PROJECT_ROOT
from src.run_all import run_full_pipeline


def test_run_full_pipeline_end_to_end(tmp_path: Path, tmp_db_url: str) -> None:
    out = run_full_pipeline(
        database_url=tmp_db_url,
        force_generate=True,
        seed=42,
        report_dir=tmp_path / "reports",
        per_period=40,
        inject_anomalies=True,
    )
    assert out["etl"]["loaded_rows"] == out["etl"]["valid_rows"]
    assert out["kri"]["total_records"] == 37
    assert out["stress"]["saved_rows"] == 18
    assert Path(out["reports"]["markdown_path"]).exists()
    assert Path(out["reports"]["html_path"]).exists()


def test_docker_packaging_files_exist_and_have_key_directives() -> None:
    dockerfile = (PROJECT_ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8")
    compose = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    dockerignore = (PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8")

    assert "FROM python:3.12-slim" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "USER appuser" in dockerfile
    assert "EXPOSE 8501" in dockerfile
    assert "python -m src.run_all" in dockerfile

    assert "postgres:16-alpine" in compose
    assert "service_healthy" in compose
    assert "docker/Dockerfile" in compose

    assert ".env" in dockerignore
    assert ".venv/" in dockerignore


def test_readme_has_six_required_headings_and_existing_screenshots() -> None:
    readme_text = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    required_headings = (
        "## Problem Tanımı ve İş Amacı",
        "## Veri Seti ve Kalite Kontrolleri",
        "## Stres Testi ve KRI Metodolojisi",
        "## Dashboard Ekran Görüntüleri",
        "## Docker / Tek Komut Kurulum",
        "## Proje Yapısı",
    )
    for heading in required_headings:
        assert heading in readme_text, f"Missing README heading: {heading}"

    image_paths = [
        p
        for p in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", readme_text)
        if not p.startswith(("http://", "https://"))
    ]
    assert len(image_paths) >= 2
    for rel_path in image_paths:
        target = PROJECT_ROOT / rel_path
        assert target.exists(), f"Missing screenshot referenced in README: {rel_path}"
        assert target.stat().st_size > 10_000, f"Screenshot looks too small: {rel_path}"
