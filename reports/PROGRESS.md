# PROGRESS.md — Oturum ve İlerleme Raporu

Bu dosya; seanslar boyunca tamamlanan kilometre taşlarını, mimari kararları, doğrulama kanıtlarını ve `backlog.md` `Done` bölümünden rotasyona uğrayan eski görev kayıtlarını kalıcı olarak belgeler.

---

## [2026-12-28 20:03] — Faz 9: Gerçek Açık Veri Doğrulaması (UCI 30.000 Kredi)
- **Durum:** Tamamlandı (Faz 8 CI `52342418889` `success`; *Faz 1* kaydı aşağıda korunduğu için `backlog.md`'den rotasyona alındı)
- **Rapor:** [real_data_validation_report.md](real_data_validation_report.md)
- **Değişen / Eklenen Dosyalar:**
  - `requirements.txt` (`xlrd>=2.0.1`), `.gitignore` (`data/*.xls`, `data/*.xlsx`, `data/*.zip`)
  - `src/adapters/uci_credit.py` (resmi UCI 350 ZIP indirme, sızıntısız 70/30 L2 lojistik PD, kanonik 15 kolon eşleme ve benchmark)
  - `reports/real_data_validation_report.md`, `README.md`, `tests/test_uci_real_adapter.py`
- **Gerçek Doğrulama Çıktıları:**
  - UCI 30K (9.000 holdout): `ROC-AUC=0.7311`, `Gini=0.4622`, `Brier=0.145832`, `DR=22.73%`, ETL `30,000/30,000/0` (`99.00 PASS`), `573` istatistiksel aykırı değer, toplam süre `9.11 sn`
  - `pytest -q` → `41 passed`
  - `ruff check src dashboard api tests` → `All checks passed!`
  - `mypy src dashboard api tests` → `Success: no issues found in 39 source files`

---

## [2026-12-28 19:58] — Faz 8: Basel III RWA/RAROC/EVA, HHI Limitler, Holt KRI Tahmini & 3 Katmanlı Compose
- **Durum:** Tamamlandı (Faz 7 CI `52341809198` 3/3 yeşil; `Done` arşivinden *Proje başlangıç kurulumu* zaten aşağıda korunduğu için `backlog.md`'den rotasyona alındı)
- **Değişen / Eklenen Dosyalar:**
  - `src/raroc_capital.py` (Basel III RWA, CET1 oranı, RAROC, EVA, fiyatlama açığı bps)
  - `src/concentration_limits.py` (HHI müşteri/sektör/bölge, Basel LEX %25, sektör/bölge limitleri)
  - `src/kri_forecasting.py` (Holt çift üstel düzleştirme, 2 çeyrek tahmin + %90 bandı, `is_forecast=True`)
  - `api/main.py` (toplam 12 endpoint: `/api/v1/capital/raroc`, `/api/v1/limits/concentration`, `/api/v1/kris/forecast`)
  - `docker-compose.yml` (`postgres` + `api` :8000 + `app` :8501), `dashboard/app.py` (7. sekme), `README.md`
  - `tests/test_dashboard.py`, `tests/test_phase8_advanced_risk.py`
- **Gerçek Doğrulama Çıktıları:**
  - GitHub Actions CI (`52341809198`, Faz 7 `b350142`) → 3/3 `success` (`Lint/Typecheck/SQLite 58s`, `Docker 52s`, `PostgreSQL 16 49s`)
  - `docker compose config --quiet` → exit `0`
  - `pytest -q` → `39 passed`
  - `ruff check src dashboard api tests` → `All checks passed!`
  - `mypy src dashboard api tests` → `Success: no issues found in 37 source files`

---

## [2026-12-28 19:54] — Faz 7: Monte Carlo VaR/CVaR, IFRS 9 Lifetime ECL, Kök Neden Şelalesi & FastAPI API
- **Durum:** Tamamlandı (Faz 6 CI `52341228912` `success` — PostgreSQL 16 + Docker + Testler 3/3 yeşil)
- **Değişen / Eklenen Dosyalar:**
  - `src/monte_carlo.py` (vektörize Gaussian Copula Monte Carlo VaR/CVaR 99.9% + yoğunlaşma ek yükü)
  - `src/ifrs9_ecl.py` (12m vs çok yıllık iskontolu Lifetime ECL ve Stage 1→2 Cliff Effect)
  - `src/attribution.py` (birebir toplamsal QoQ EL kök neden ayrıştırması + Türkçe özet)
  - `api/__init__.py`, `api/main.py` (9 endpoint'li FastAPI REST API + Pydantic şemaları)
  - `dashboard/app.py` (6. sekme: Ekonomik Sermaye, IFRS 9 & Kök Neden + histogram ve şelale grafikleri)
  - `requirements.txt`, `requirements-dev.txt`, `AGENTS.md`, `.github/workflows/ci.yml`, `README.md`
  - `tests/test_dashboard.py`, `tests/test_phase7_quant_and_api.py`
- **Gerçek Doğrulama Çıktıları:**
  - GitHub Actions CI (`52341228912`, Faz 6 `faeaf20`) → `conclusion: success`
  - `pytest` → `35 passed`
  - `ruff check src dashboard api tests` → `All checks passed!`
  - `mypy src dashboard api tests` → `Success: no issues found in 33 source files`

---

## [2026-12-28 19:48] — Faz 6: PostgreSQL 16 Düzeltmesi, Model Validasyon, LendingClub Adaptörü, Alarm Dağıtıcısı & Streamlit Cloud
- **Durum:** Tamamlandı
- **Değişen / Eklenen Dosyalar:**
  - `sql/bi_views.sql`, `sql/kri_queries.sql` (tüm `ROUND` çağrıları `ROUND(CAST(... AS NUMERIC), n)` ile PostgreSQL 16 uyumlu hale getirildi)
  - `src/model_validation.py` (PSI drift, IFRS 9/rating geçiş matrisi, PD backtesting, Brier, ROC-AUC/Gini)
  - `src/adapters/__init__.py`, `src/adapters/lending_club.py`, `data/sample_lending_club.csv` (20 satırlık açık veri örneği)
  - `src/alert_dispatcher.py` (Slack/Teams webhook JSON payload, varsayılan `dry-run`)
  - `.streamlit/config.toml`, `dashboard/app.py` (5. sekme: Model Validasyonu & Migrasyon), `src/run_all.py`, `src/config.py`, `.gitignore`, `README.md`
  - `tests/test_dashboard.py`, `tests/test_phase6_validation_adapters_alerts.py`
  - Raporlar: `reports/model_validation_report.md`, `reports/kri_alerts_payload.json`
- **Gerçek Doğrulama Çıktıları:**
  - `src.run_all --generate` → `ETL: 3002/2988/14 score=98.03 PASS`, `KRI: 37`, `Stress: 18`, `Validation: pd_psi=0.2356 (MODERATE_DRIFT) auc=1.0`, `Alerts: count=5 mode=dry_run`
  - `pytest -v` → `31 passed in 4.63s`
  - `ruff check src dashboard tests` → `All checks passed!`
  - `mypy src dashboard tests` → `Success: no issues found in 27 source files`

---

## [2026-12-28 15:02] — Faz 5: GitHub Actions CI, Power BI/DAX ve Canlı What-If / Ters Stres Testi
- **Durum:** Tamamlandı
- **Değişen / Eklenen Dosyalar:**
  - `.github/workflows/ci.yml` (`lint-typecheck-test`, `postgres-integration` / `postgres:16-alpine`, `docker-build`)
  - `sql/bi_views.sql` (`vw_fact_exposures`, `vw_dim_obligor`, `vw_kri_scorecard`, `vw_stress_summary`)
  - `bi/powerbi_measures.dax` (Power BI DAX ölçü kütüphanesi)
  - `src/config.py`, `src/db.py` (`init_bi_views` + `init_schema` otomatik görünüm kurulumu)
  - `src/stress_test.py` (`run_what_if_scenario`, `compute_reverse_stress_test`)
  - `dashboard/app.py` (Stres Testi sekmesinde canlı 5 slider What-If ve Ters Stres Testi)
  - `README.md`, `tests/test_phase4_packaging.py`, `tests/test_phase5_extensions.py`
- **Gerçek Doğrulama Çıktıları:**
  - `src.run_all --generate` → `ETL: total=3002 valid=2988 quarantined=14 score=98.03 status=PASS`, `KRI: latest=2026-06-30 total=37 G=9 A=18 R=10`, `Stress: date=2026-06-30 saved_rows=18`
  - `pytest -v` → `26 passed in 3.90s`
  - `ruff check src dashboard tests` → `All checks passed!`
  - `mypy src dashboard tests` → `Success: no issues found in 22 source files`

---

## [2026-12-28 14:09] — Faz 4: Tek Komut Boru Hattı, Docker Paketleme, Ekran Görüntüleri ve README
- **Durum:** Tamamlandı (`docker build` daemon kapalı olduğu için `"ölçülmedi"`)
- **Ekran Görüntüleri:** `docs/screenshots/dashboard_overview.png` (165 KB), `docs/screenshots/executive_report_html.png` (140 KB)
- **Değişen / Eklenen Dosyalar:**
  - `src/run_all.py`, `docker/Dockerfile`, `docker-compose.yml`, `.dockerignore`, `AGENTS.md`
  - `README.md` (6 zorunlu başlık, gerçek ölçülmüş metrikler ve ekran görüntüleri)
  - `docs/screenshots/dashboard_overview.png`, `docs/screenshots/executive_report_html.png`
  - `tests/test_phase4_packaging.py`
  - Güncellenen raporlar: `reports/phase1_data_quality_report.md`, `reports/phase2_kri_stress_report.md`, `reports/executive_risk_report.{md,html}`
- **Gerçek Doğrulama Çıktıları:**
  - `src.run_all --generate` → `ETL: total=3002 valid=2988 quarantined=14 score=98.03 status=PASS`, `KRI: latest=2026-06-30 total=37 G=9 A=18 R=10`, `Stress: date=2026-06-30 saved_rows=18`
  - `pytest -v` → `22 passed in 2.94s`
  - `ruff check src dashboard tests` → `All checks passed!`
  - `mypy src dashboard tests` → `Success: no issues found in 21 source files`
  - `docker compose config --quiet` → exit `0`
  - `docker build` → **ölçülmedi (Docker Desktop daemon çalışmıyor)**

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
