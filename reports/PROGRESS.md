# PROGRESS.md — Oturum ve İlerleme Raporu

Bu dosya; seanslar boyunca tamamlanan kilometre taşlarını, mimari kararları, doğrulama kanıtlarını ve `backlog.md` `Done` bölümünden rotasyona uğrayan eski görev kayıtlarını kalıcı olarak belgeler.

---

## [2026-12-28 13:54] — Faz 3: Otomatik Rapor Üretici ve Streamlit Yönetim Paneli
- **Durum:** Tamamlandı
- **Raporlar:** [executive_risk_report.md](executive_risk_report.md), [executive_risk_report.html](executive_risk_report.html)
- **Değişen / Eklenen Dosyalar:**
  - `requirements.txt` (`streamlit>=1.40`, `plotly>=5.24`, `Jinja2>=3.1`)
  - `AGENTS.md`, `src/config.py`
  - `src/report_generator.py` (6 bölümlü Markdown ve CDN'siz Jinja2 HTML yönetici raporu üretici; eksik verilerde `"ölçülmedi"`)
  - `dashboard/__init__.py`, `dashboard/app.py` (5 KPI kartı, 4 sekme, Plotly grafikleri, otomatik DB bootstrap, canlı `.md`/`.html` indirme)
  - `tests/test_report_generator.py`, `tests/test_dashboard.py`
- **Gerçek Doğrulama Çıktıları:**
  - `src.report_generator --output-dir reports --basename executive_risk_report` → `reporting_date: 2026-06-30`, `red_count: 5`, `amber_count: 1`, `green_count: 1`, `stress_scenarios_count: 3`, `dq_status: PASS`
  - `pytest -v` → `19 passed in 2.58s`
  - `ruff check src dashboard tests` → `All checks passed!`
  - `mypy src dashboard tests` → `Success: no issues found in 19 source files`

---

## [2026-12-28 13:47] — Faz 2: KRI Eşik Alarmları ve Stres Testi Simülasyonu
- **Durum:** Tamamlandı
- **Rapor:** [phase2_kri_stress_report.md](phase2_kri_stress_report.md)
- **Değişen / Eklenen Dosyalar:**
  - `CONST.md`, `src/config.py` (7 KRI tanımı, 3 makro stres senaryosu, Vasicek %99.9 sabitleri)
  - `sql/kri_queries.sql` (5 taşınabilir ANSI SQL sorgusu: `quarterly_portfolio_kris`, `kri_threshold_breaches`, `kri_period_trends`, `segment_risk_breakdown`, `stress_scenario_summary`)
  - `src/db.py` (`load_named_sql_queries`, `query_dataframe`, `replace_kri_history`, `replace_stress_test_results`)
  - `src/kri_engine.py`, `src/stress_test.py`
  - `tests/test_kri_engine.py`, `tests/test_stress_test.py`
- **Gerçek Doğrulama Çıktıları:**
  - `src.kri_engine` → `latest_date: 2026-06-30`, `total_records: 37`, `green_count: 9`, `amber_count: 18`, `red_count: 10`, `active_breaches_count: 28`, `latest_breaches_count: 6`
  - `src.stress_test --report reports/phase2_kri_stress_report.md` → `run_id: STR-20261228T104742Z-76e3f9`, `saved_rows: 18`; `Baseline` EL `35,690,009.56` (`cap_impact=0.00%`), `Adverse` EL `61,944,099.27` (`cap_impact=29.16%`), `Severely_Adverse` EL `110,280,140.01` (`cap_impact=82.85%`)
  - `pytest -v` → `15 passed in 0.85s`
  - `ruff check src tests` → `All checks passed!`
  - `mypy src tests` → `Success: no issues found in 14 source files`

---

## [2026-12-28 13:04] — Faz 1: ETL ve Veri Kalitesi Boru Hattı
- **Durum:** Tamamlandı
- **Rapor:** [phase1_data_quality_report.md](phase1_data_quality_report.md)
- **Değişen / Eklenen Dosyalar:**
  - `requirements.txt`, `requirements-dev.txt`, `pyproject.toml`, `.env.example`, `.gitignore`, `data/.gitkeep`
  - `CONST.md`, `AGENTS.md` (proje özeti, gerçek komutlar ve sahiplik sınırları dolduruldu)
  - `sql/schema.sql` (PostgreSQL ve SQLite uyumlu 5 tablo + 6 indeks)
  - `src/__init__.py`, `src/config.py`, `src/db.py`, `src/data_generator.py`, `src/quality_checks.py`, `src/etl.py`
  - `tests/conftest.py`, `tests/test_data_generator.py`, `tests/test_quality_checks.py`, `tests/test_etl.py`
- **Gerçek Doğrulama Çıktıları:**
  - `src.etl --generate --report reports/phase1_data_quality_report.md` → `run_id: ETL-20261228T100408Z-1564a5`, `total_rows: 3002`, `valid_rows: 2988`, `quarantined_rows: 14`, `loaded_rows: 2988`, `missing_value_count: 3`, `outlier_count: 50`, `schema_violation_count: 0`, `consistency_violation_count: 5`, `quality_score: 98.03`, `status: PASS`, `issue_count: 11`
  - `pytest -v` → `9 passed in 0.53s`
  - `ruff check src tests` → `All checks passed!`
  - `mypy src tests` → `Success: no issues found in 10 source files`

---

## [2026-12-28 12:27] — Proje Başlangıç Kurulumu
- **Durum:** Tamamlandı
- **Kapsam:**
  - `AGENTS.md` tek kaynak (SSOT) ve `GEMINI.md` / `CLAUDE.md` ince yönlendiricileri kuruldu.
  - `@CONST.md` değişmez kurallar ve sistem sabitleri kütüğü oluşturuldu.
  - `@backlog.md` Anti-Half-Done kalkanı ve `@backlog-log.md` çalışma logu bağlandı.
  - `reports/` dizini merkezi analiz ve rapor arama merkezi olarak tayin edildi.
  - `.env` gizlilik koruması `.gitignore` ile sağlandı.
  - Yerel Git deposu başlatıldı ve ilk sürüm commit'lendi.
