<div align="center">

# 🛡️ Otomatik Kurumsal Risk, Stres Testi ve KRI İzleme Boru Hattı

**Automated Enterprise Risk, Stress Testing & KRI Monitoring Platform**

[![CI](https://github.com/Cenkckr/enterprise-risk-kri-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/Cenkckr/enterprise-risk-kri-pipeline/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%7C%20SQLite-4169E1?logo=postgresql&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-12%20Endpoints-009688?logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-7%20Tabs-FF4B4B?logo=streamlit&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-3--Tier%20Compose-2496ED?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/pytest-41%20passed-22C55E?logo=pytest&logoColor=white)
![UCI 30K](https://img.shields.io/badge/UCI%2030K%20AUC-0.7311-38BDF8)
![License](https://img.shields.io/badge/License-MIT-F59E0B)

[Problem Tanımı](#problem-tanımı-ve-iş-amacı) •
[Mimari](#-mimari-akış) •
[Veri & Kalite](#veri-seti-ve-kalite-kontrolleri) •
[Metodoloji](#stres-testi-ve-kri-metodolojisi) •
[Ekran Görüntüleri](#dashboard-ekran-görüntüleri) •
[Kurulum](#docker--tek-komut-kurulum) •
[Proje Yapısı](#proje-yapısı)

</div>

---

Python 3.12, SQLAlchemy 2.x (PostgreSQL 16 ve yerel SQLite fallback), FastAPI, Streamlit, Plotly, Power BI/DAX ve Docker kullanılarak geliştirilmiş; uçtan uca tekrarlanabilir veri kalite denetimi, Anahtar Risk Göstergeleri (KRI) eşik alarmı, Basel III/ASRF ve Monte Carlo stres testi simülasyonu, IFRS 9 Lifetime ECL, model validasyonu ve otomatik dönemlik yönetim raporlama platformudur.

## 🏗️ Mimari Akış

```mermaid
flowchart LR
    subgraph SRC["1. Veri Kaynakları"]
        S1["Sentetik 6Q Portföy<br/>(3.002 satır, seed=42)"]
        S2["UCI 30.000 Gerçek Kredi<br/>(Yeh & Lien, 2009)"]
        S3["LendingClub Adaptörü<br/>(Açık CSV eşleme)"]
    end

    subgraph ETL["2. ETL & Kalite"]
        E1["dtype=str Ingest &<br/>Şema/Tip/IFRS 9 Kontrol"]
        E2["Karantina CSV<br/>(data/quarantined_rows.csv)"]
    end

    subgraph DB["3. Veri Katmanı"]
        D1["PostgreSQL 16 / SQLite<br/>(5 Tablo + 6 İndeks)"]
        D2["4 Power BI Yıldız Şema View<br/>(sql/bi_views.sql)"]
    end

    subgraph ENG["4. Risk & Kantitatif Motorlar"]
        M1["KRI Alarmları &<br/>Holt Tahmini"]
        M2["Basel ASRF, What-If &<br/>Ters Stres Testi"]
        M3["Monte Carlo VaR/CVaR<br/>(Gaussian Copula)"]
        M4["IFRS 9 Lifetime ECL &<br/>Cliff Effect"]
        M5["Basel III RWA/RAROC,<br/>HHI & EL Attribution"]
    end

    subgraph OUT["5. Sunum & Dağıtım"]
        O1["Streamlit Panel<br/>(7 Sekme, Plotly)"]
        O2["FastAPI REST API<br/>(12 Uç, Swagger)"]
        O3["Power BI / DAX<br/>(powerbi_measures.dax)"]
        O4["Markdown / HTML Rapor<br/>& Slack/Teams JSON"]
    end

    S1 & S2 & S3 --> E1
    E1 --> E2
    E1 --> D1
    D1 --> D2
    D1 --> M1 & M2 & M3 & M4 & M5
    D2 --> O3
    M1 & M2 & M3 & M4 & M5 --> O1 & O2 & O4
```

---

## Problem Tanımı ve İş Amacı

Kurumsal risk, kredi riski, model validasyonu ve veri mühendisliği/BI ekipleri dönemlik portföy izleme süreçlerinde üç temel zorlukla karşılaşır:

1. **Dağınık ve hatalı ham risk verileri:** Eksik değerler, mükerrer pozisyon anahtarları, alan sınırı dışı PD/LGD/EAD kayıtları ve Basel/IFRS 9 tutarsızlıkları (ör. `DPD >= 90` olduğu halde Stage 1 ve `is_default = 0` görünmesi) raporlama güvenilirliğini bozar.
2. **Geç fark edilen KRI eşik ihlalleri:** NPL oranı, beklenen kayıp (EL/EAD), Stage 2 payı, müşteri yoğunlaşması ve teminat karşılama gibi göstergelerin çeyreklik trendleri manuel tablolarda geç yakalanır.
3. **Tekrarlanabilir stres testi ve yönetim raporlaması eksikliği:** Baz, olumsuz ve aşırı olumsuz makro senaryoların segment kırılımında simüle edilmesi ve yönetime sunulabilir Markdown/HTML çıktılara dönüştürülmesi zaman alır.

Bu boru hattı; ham kredi portföyünü tek komutla (`python -m src.run_all`) doğrulayan, hatalı satırları karantinaya alan, taşınabilir ANSI SQL sorguları ile KRI trafik ışığı alarmları üreten, Basel ASRF/Monte Carlo stres testleri çalıştıran ve hem etkileşimli Streamlit panelinde hem FastAPI servisinde hem de bağımsız Markdown/HTML raporlarda sunan uçtan uca bir referans mimaridir.

---

## Veri Seti ve Kalite Kontrolleri

- **Veri Kaynağı:** Varsayılan olarak tekrarlanabilir **sentetik kurumsal kredi riski portföy üreticisi** (`src/data_generator.py`, `seed=42`, `numpy.random.default_rng`) kullanılır. 6 çeyrek (`2025-03-31` – `2026-06-30`) × 500 pozisyon = 3.000 temel kayıt ve boru hattının karantina davranışını gerçekçi biçimde sınamak için 2 mükerrer PK dahil deterministik anomaliler (`3.002` ham satır) üretilir.
- **Harici CSV Desteği:** Aynı 15 zorunlu kolonu içeren açık kredi riski veri setleri (`python -m src.etl --input <dosya.csv>`) doğrudan işlenebilir.
- **Şema ve Karantina:** `sql/schema.sql` hem PostgreSQL hem SQLite ile uyumlu 5 tablo (`portfolio_exposures`, `data_quality_runs`, `data_quality_issues`, `kri_history`, `stress_test_results`) içerir. Ham CSV `dtype=str, keep_default_na=False` ile okunur; böylece tip hataları pandas tarafından gizlenmeden `src/quality_checks.py` tarafından yakalanır.

### Gerçek Ölçülen ETL ve Veri Kalitesi Özeti (`seed=42`)

| Metrik | Ölçülen Değer |
| --- | ---: |
| Toplam Ham Satır | 3,002 |
| Geçerli (Temiz) Satır | 2,988 |
| Karantinaya Alınan Satır | 14 |
| Eksik Değer (`MISSING`) | 3 |
| Aykırı / Sınır Dışı Değer (`OUTLIER` — 6 alan ihlali + 44 IQR `WARN`) | 50 |
| Şema İhlali (`SCHEMA`) | 0 |
| Tutarlılık İhlali (`CONSISTENCY` — 3 `ERROR` + 2 `WARN`) | 5 |
| Kalite Skoru | **98.03 / 100.00** |
| Durum | **PASS** |

*Detaylı bulgu tablosu:* [`reports/phase1_data_quality_report.md`](reports/phase1_data_quality_report.md)

### Gerçek Açık Veri Doğrulaması (UCI 30.000 Kredi)

Boru hattı, kamuya açık **UCI Default of Credit Card Clients (30.000 gerçek müşteri, Yeh & Lien 2009)** veri seti üzerinde de uçtan uca ve **sızıntısız (%70 eğitim / %30 holdout)** PD kalibrasyonuyla doğrulanmıştır:

| Metrik | Gerçek Ölçüm |
| --- | ---: |
| Toplam Gerçek Kayıt / Karantina | 30,000 / 0 (`quality_score`: **99.00 PASS**, 573 istatistiksel aykırı değer) |
| Holdout (9.000 satır) **ROC-AUC / Gini** | **0.7311 / 0.4622** |
| Holdout Brier Score | **0.145832** |
| Ortalama Öngörülen PD vs Gerçekleşen DR | 22.13% vs 22.73% (fark: -0.60 puan) |
| KRI Dağılımı | 2 `GREEN`, 2 `AMBER`, 3 `RED` |
| Stres Testi EL (`Baseline` → `Severely_Adverse`) | 787.26M → 2,262.79M |
| Toplam Duvar Saati Süresi (PD + ETL + KRI + Stres + RAROC) | **9.11 sn** |

*Tam benchmark raporu:* [`reports/real_data_validation_report.md`](reports/real_data_validation_report.md) (ham `.xls` ve benchmark `.db` dosyaları `.gitignore`'dadır; tekrar çalıştırmak için `python -m src.adapters.uci_credit --download`).

---

## Stres Testi ve KRI Metodolojisi

### 1. KRI Trafik Işığı Eşikleri (`sql/kri_queries.sql` & `src/kri_engine.py`)

Tüm portföy KRI hesaplamaları CTE ve pencere fonksiyonları (`ROW_NUMBER`, `LAG`) kullanan taşınabilir ANSI SQL sorgularında (`sql/kri_queries.sql`) tanımlanır. PostgreSQL 16 tam uyumluluğu için tüm `ROUND` çağrıları `ROUND(CAST(... AS NUMERIC), n)` olarak yazılmıştır.

| KRI Kodu | Gösterge | Yön | Yeşil | Sarı | Kırmızı | 2026-06-30 Değeri | Durum |
| --- | --- | --- | --- | --- | --- | ---: | --- |
| `KRI_NPL_RATIO` | NPL / Temerrüt Oranı (EAD %) | `HIGHER_IS_WORSE` | `< 3.0` | `3.0–<5.0` | `>= 5.0` | 6.18% | **RED** |
| `KRI_EL_RATE` | Beklenen Kayıp Oranı (EL / EAD %) | `HIGHER_IS_WORSE` | `< 2.5` | `2.5–<4.0` | `>= 4.0` | 4.76% | **RED** |
| `KRI_STAGE2_SHARE` | IFRS 9 Stage 2 Payı (EAD %) | `HIGHER_IS_WORSE` | `< 8.0` | `8.0–<12.0` | `>= 12.0` | 13.81% | **RED** |
| `KRI_HIGH_RISK_SHARE` | Yüksek Riskli Derece Payı (B/CCC/D %) | `HIGHER_IS_WORSE` | `< 18.0` | `18.0–<25.0` | `>= 25.0` | 30.65% | **RED** |
| `KRI_TOP10_CONC` | İlk 10 Müşteri Yoğunlaşması (EAD %) | `HIGHER_IS_WORSE` | `< 40.0` | `40.0–<50.0` | `>= 50.0` | 45.88% | **AMBER** |
| `KRI_COLLATERAL_COV` | Teminat Karşılama Oranı (%) | `LOWER_IS_WORSE` | `>= 90.0` | `88.0–<90.0` | `< 88.0` | 87.84% | **RED** |
| `KRI_DQ_SCORE` | Veri Kalitesi Skoru | `LOWER_IS_WORSE` | `>= 95.0` | `85.0–<95.0` | `< 85.0` | 98.03 | **GREEN** |

*6 çeyrek boyunca toplam `kri_history` kaydı:* **37** (`9 GREEN`, `18 AMBER`, `10 RED`; son dönem `2026-06-30`: `6` aktif ihlal).

### 2. Makro Stres Testi & Basel ASRF (Vasicek %99.9) (`src/stress_test.py`)

- **Senaryo Şokları:**
  - `Baseline`: `pd_multiplier=1.00`, `lgd_add_on=0.00`, `collateral_haircut=0.00`, `ead_ccf_shock=1.00`
  - `Adverse`: `pd_multiplier=1.65`, `lgd_add_on=0.08`, `collateral_haircut=0.15`, `ead_ccf_shock=1.05`
  - `Severely_Adverse`: `pd_multiplier=2.60`, `lgd_add_on=0.18`, `collateral_haircut=0.30`, `ead_ccf_shock=1.12`
- **Beklenmeyen Kayıp (UL):** Tek faktörlü Basel ASRF Vasicek modeli (`confidence=0.999`, segment varlık korelasyonu `rho`: Corporate `0.20`, SME `0.12`, Retail_Mortgage `0.15`, Consumer `0.04`, Financial_Institutions `0.24`).
- **Sermaye Etki Oranı:** `((stressed_el - baseline_el) / (baseline_total_ead * 0.12)) * 100`.

### Gerçek Ölçülen Stres Testi Sonuçları (`2026-06-30`, Portföy Geneli `ALL`)

| Senaryo | Toplam EAD | Ağ. PD (%) | Ağ. LGD (%) | Expected Loss (EL) | UL (Vasicek 99.9%) | EL Oranı (%) | Sermaye Etkisi (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Baseline` | 750,254,775.63 | 11.52 | 38.20 | 35,690,009.56 | 70,941,580.97 | 4.76 | 0.00 |
| `Adverse` | 787,767,514.41 | 14.90 | 49.94 | 61,944,099.27 | 114,389,229.54 | 7.86 | 29.16 |
| `Severely_Adverse` | 840,285,348.71 | 19.88 | 63.68 | 110,280,140.01 | 170,236,757.33 | 13.12 | 82.85 |

*Detaylı segment kırılımı ve raporlar:* [`reports/executive_risk_report.md`](reports/executive_risk_report.md) · [`reports/executive_risk_report.html`](reports/executive_risk_report.html) · [`reports/model_validation_report.md`](reports/model_validation_report.md)

### 3. İleri Düzey Kantitatif & BI Modüller

- **Canlı What-If & Ters Stres Testi (`src/stress_test.py`):** 5 etkileşimli makro kaydırıcı ve hedef Tier-1 sermaye erimesi (%25–%100) için bisection çözücüsü.
- **Monte Carlo Ekonomik Sermaye (`src/monte_carlo.py`):** `obligor_id` düzeyinde çok faktörlü Gaussian Copula simülasyonu (`VaR 99.9%`, `CVaR 97.5%`, tekil müşteri yoğunlaşma ek yükü).
- **IFRS 9 Lifetime ECL & Cliff Effect (`src/ifrs9_ecl.py`):** 12 aylık vs çok yıllık iskontolu Lifetime ECL ve Stage 1→2 geçişinde %20 göç sıçrama analizi.
- **Basel III RWA, CET1 & RAROC / EVA (`src/raroc_capital.py`):** Segment bazlı sermaye tahsisi, Hurdle Rate (%15) karşılaştırması ve fiyatlama açığı (`bps`).
- **Konsantrasyon (HHI) & Basel LEX Limitleri (`src/concentration_limits.py`):** Müşteri/sektör/bölge HHI ve %25 tekil müşteri büyük risk limiti.
- **KRI Erken Uyarı Tahmini (`src/kri_forecasting.py`):** Holt çift üstel düzleştirme ile 2 çeyrek ileri projeksiyon ve %90 tahmin bandı.
- **EL Kök Neden Ayrıştırması (`src/attribution.py`):** Segment, sektör ve ilk 5 müşteri katkısına birebir toplamsal $\Delta$EL şelalesi.
- **Power BI / DAX Semantik Katmanı (`sql/bi_views.sql` & `bi/powerbi_measures.dax`):** 4 taşınabilir yıldız şema görünümü ve hazır DAX ölçü kütüphanesi.

---

## Dashboard Ekran Görüntüleri

Aşağıdaki görseller yerel ortamda çalışan gerçek uygulamadan ve üretilen bağımsız HTML rapordan yakalanmıştır:

### 1. Streamlit KRI, Stres Testi ve Veri Kalitesi Paneli
![Streamlit Dashboard Overview](docs/screenshots/dashboard_overview.png)

### 2. Otomatik Bağımsız HTML Yönetim Raporu
![Executive HTML Risk Report](docs/screenshots/executive_report_html.png)

---

## Docker / Tek Komut Kurulum

### A) Yerel Kurulum ve Tek Komut Boru Hattı (SQLite Fallback)

```bash
python -m venv .venv
# Windows:
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m src.run_all --generate
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

### B) Docker Compose (3 Katmanlı: PostgreSQL 16 + FastAPI + Streamlit)

```bash
docker compose up --build
```

Uygulama açılışta `python -m src.run_all` çalıştırıp PostgreSQL şemasını ve verileri idempotent olarak yükler; FastAPI Swagger arayüzünü `http://localhost:8000/docs`, Streamlit panelini ise `http://localhost:8501` adresinde başlatır.

### C) Tek Konteyner Docker Çalıştırma (SQLite)

```bash
docker build -f docker/Dockerfile -t enterprise-risk-kri-pipeline .
docker run --rm -p 8501:8501 enterprise-risk-kri-pipeline
```

> **Canlı CI Doğrulaması:** GitHub Actions CI (`lint-typecheck-test`, `postgres-integration`, `docker-build`) tüm 3 iş akışıyla **yeşil** olarak doğrulanmıştır (ör. Faz 8 koşum: [`52342418889`](https://github.com/Cenkckr/enterprise-risk-kri-pipeline/actions/runs/52342418889)).

### D) Streamlit Community Cloud Canlı Demo Yayını (3 Adım)

1. https://share.streamlit.io adresinde GitHub hesabınızla giriş yapın.
2. **New app** → Repository: `Cenkckr/enterprise-risk-kri-pipeline`, Branch: `main`, Main file path: `dashboard/app.py` seçin.
3. **Deploy** butonuna tıklayın (`.streamlit/config.toml` koyu temayı ve `ensure_pipeline_data()` boş veritabanında otomatik kurulumu sağlar).

### E) FastAPI REST API Servisi (12 Endpoint, Swagger UI)

```bash
.\.venv\Scripts\python.exe -m uvicorn api.main:app --reload --port 8000
```

Etkileşimli OpenAPI dokümantasyonu `http://127.0.0.1:8000/docs` adresindedir:
- `GET /health`
- `GET /api/v1/kris/latest`, `GET /api/v1/kris/breaches`, `GET /api/v1/kris/forecast`
- `GET /api/v1/stress/summary`, `POST /api/v1/stress/what-if`, `POST /api/v1/stress/reverse`
- `GET /api/v1/attribution/latest`, `GET /api/v1/ifrs9/ecl`, `GET /api/v1/economic-capital/monte-carlo`
- `GET /api/v1/capital/raroc`, `GET /api/v1/limits/concentration`

---

## Proje Yapısı

```text
enterprise-risk-kri-pipeline/
├── data/                        # Üretilen yerel veri (.gitignore'da; örnek CSV takip edilir)
├── sql/
│   ├── schema.sql               # PostgreSQL 16 & SQLite uyumlu 5 tablo + 6 indeks
│   ├── kri_queries.sql          # 5 taşınabilir ANSI SQL KRI & stres sorgusu
│   └── bi_views.sql             # 4 yıldız şema Power BI / BI görünümü
├── bi/
│   └── powerbi_measures.dax     # Hazır Power BI DAX ölçü kütüphanesi
├── .github/workflows/
│   └── ci.yml                   # Ruff, MyPy, pytest, PostgreSQL 16 & Docker CI
├── src/
│   ├── config.py                # Sistem sabitleri, KRI eşikleri ve stres senaryoları
│   ├── db.py                    # SQLAlchemy 2.x motor, şema ve idempotent yazım katmanı
│   ├── data_generator.py        # Deterministik sentetik portföy üreticisi (seed=42)
│   ├── quality_checks.py        # Şema, tip, eksik, mükerrer, IQR ve IFRS 9 tutarlılık motoru
│   ├── etl.py                   # Ham ingest -> doğrulama -> karantina -> DB yükleme
│   ├── kri_engine.py            # KRI eşik değerlendirme (GREEN/AMBER/RED) & geçmiş kayıt
│   ├── stress_test.py           # Baz / Olumsuz / Aşırı Olumsuz + What-If / Reverse Stress
│   ├── monte_carlo.py           # Vektörize Gaussian Copula Monte Carlo (VaR/CVaR 99.9%)
│   ├── ifrs9_ecl.py             # 12m vs Lifetime ECL ve Stage 1->2 Cliff Effect analizi
│   ├── attribution.py           # Deterministik QoQ EL kök neden ayrıştırması
│   ├── raroc_capital.py         # Basel III RWA, CET1, RAROC & EVA sermaye tahsisi
│   ├── concentration_limits.py  # HHI yoğunlaşma & Basel LEX %25 limit izleme
│   ├── kri_forecasting.py       # Holt çift üstel düzleştirme KRI erken uyarı tahmini
│   ├── model_validation.py      # PSI drift, IFRS 9/rating geçiş matrisi ve PD backtesting
│   ├── alert_dispatcher.py      # Slack/Teams webhook JSON alarm dağıtıcısı (dry-run varsayılan)
│   ├── report_generator.py      # Otomatik dönemlik Markdown & CDN'siz HTML rapor üretici
│   ├── adapters/
│   │   ├── lending_club.py      # Açık LendingClub CSV -> kanonik 15 kolon adaptörü
│   │   └── uci_credit.py        # UCI 30K gerçek kredi indirme, PD modeli & benchmark
│   └── run_all.py               # Tek komut uçtan uca 6 aşamalı orkestratör
├── api/main.py                  # FastAPI REST API (12 endpoint, Swagger/OpenAPI)
├── .streamlit/config.toml       # Streamlit Community Cloud koyu tema yapılandırması
├── dashboard/
│   └── app.py                   # 5 KPI kartlı, 7 sekmeli Streamlit + Plotly yönetim paneli
├── docker/
│   └── Dockerfile               # Non-root python:3.12-slim + healthcheck imajı
├── docs/screenshots/            # Gerçek dashboard ve HTML rapor ekran görüntüleri
├── reports/                     # Üretilen kalite, stres, validasyon ve yönetici raporları
├── tests/                       # 41 birim, entegrasyon, AppTest ve API testi
├── docker-compose.yml           # 3 katmanlı PostgreSQL 16 + FastAPI + Streamlit
├── LICENSE                      # MIT Lisansı
├── pyproject.toml               # pytest, ruff ve mypy yapılandırması
├── requirements.txt
└── requirements-dev.txt
```

### Doğrulama Komutları

```bash
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m ruff check src dashboard api tests
.\.venv\Scripts\python.exe -m mypy src dashboard api tests
```
