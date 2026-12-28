# CONST.md — Değişmez Proje Gerçekleri ve Sistem Sabitleri

> [!NOTE]
> Bu dosya projenin teknik mimarisini, değiştirilemez kurallarını, sistem sabitlerini ve temel kısıtlarını tanımlar.
> Bu dosyadaki kurallar ve sınırlar kullanıcı onayı olmaksızın gevşetilemez veya çiğnenemez.

---

## 1. Proje Kimliği ve Temel Amaç
- **Proje Adı:** Otomatik Kurumsal Risk, Stres Testi ve KRI İzleme Boru Hattı (`enterprise-risk-kri-pipeline`)
- **Oluşturulma Tarihi:** 2026-12-28 12:27
- **Açıklama:** Kurumsal risk, kredi riski, model validasyonu ve veri/BI ekipleri için otomatik veri kalite kontrolü, Anahtar Risk Göstergeleri (KRI) eşik alarmı, stres testi simülasyonu ve yönetim raporlama boru hattıdır.

---

## 2. Değişmez Mimari Kurallar ve Kısıtlar
- **Teknoloji Yığını:** Python 3.12+, SQLAlchemy 2.x, PostgreSQL (birincil SQL lehçesi) ve yerel geliştirme/test için SQLite fallback (`DATABASE_URL`), Streamlit, Docker.
- **Taşınabilir SQL Şeması:** `sql/schema.sql` hem PostgreSQL hem SQLite üzerinde değişiklik gerektirmeden çalışmalıdır (`TEXT` deterministik PK, `DOUBLE PRECISION`, `INTEGER`, `DATE`, `CHECK`).
- **Determinizm:** Sentetik portföy üretimi `numpy.random.default_rng(seed=42)` ile tamamen tekrarlanabilirdir; aynı şemaya uyan harici CSV dosyaları doğrudan işlenebilir.
- **Anti-Halüsinasyon:** Hiçbir alarm sayısı, kalite skoru, performans yüzdesi veya stres testi sonucu uydurulamaz; ölçülmemiş değerler `"ölçülmedi"` olarak işaretlenir ve yalnızca gerçek çalıştırma çıktıları belgelenir.
- **Güvenlik ve Dizin Yapısı:** `sql/`, `src/`, `dashboard/`, `docker/`, `tests/`, `data/` (büyük/üretilen veri dosyaları `.gitignore` içinde), `reports/`. `.env` asla git'e eklenmez.

---

## 3. Sistem Sabitleri ve Konfigürasyon Sınırları
- **Zorunlu Ham Kolonlar:** `reporting_date`, `exposure_id`, `obligor_id`, `segment`, `sector`, `region`, `internal_rating`, `ead`, `pd`, `lgd`, `days_past_due`, `ifrs9_stage`, `collateral_value`, `interest_rate`, `is_default`.
- **Geçerli Segmentler:** `Corporate`, `SME`, `Retail_Mortgage`, `Consumer`, `Financial_Institutions`.
- **Geçerli İç Dereceler:** `AAA`, `AA`, `A`, `BBB`, `BB`, `B`, `CCC`, `D`.
- **Basel / IFRS 9 Çapraz Alan Tutarlılık Kuralları:**
  - `days_past_due >= 90` ⇒ `ifrs9_stage == 3` ve `is_default == 1` (`ERROR`, karantina).
  - `internal_rating == 'D'` ⇒ `ifrs9_stage == 3` ve `is_default == 1` (`ERROR`, karantina).
  - `30 <= days_past_due < 90` ⇒ `ifrs9_stage >= 2` (`WARN`, izleme uyarısı).
- **Veri Kalite Skoru ve Statü Eşikleri:**
  - `quality_score = round(max(0.0, min(100.0, (valid_rows / total_rows) * 100.0 - min(10.0, warn_issue_count * 0.5))), 2)` (`total_rows == 0` ise `0.0`).
  - `PASS`: `quality_score >= 95.0` ve eksik zorunlu kolon / fatal şema hatası yok.
  - `WARN`: `85.0 <= quality_score < 95.0` ve fatal şema hatası yok.
  - `FAIL`: `quality_score < 85.0` veya eksik zorunlu kolon.
- **Varsayılan Çevre Değerleri:** `DATABASE_URL=sqlite:///data/risk_pipeline.db`, `DATA_SEED=42`, `RAW_DATA_PATH=data/raw_portfolio.csv`.
- **KRI Eşik Tablosu (Faz 2):**
  | KRI Kodu | Gösterge | Yön | Yeşil | Sarı | Kırmızı |
  | --- | --- | --- | --- | --- | --- |
  | `KRI_NPL_RATIO` | NPL / Temerrüt Oranı (EAD %) | `HIGHER_IS_WORSE` | `< 3.0` | `3.0 - < 5.0` | `>= 5.0` |
  | `KRI_EL_RATE` | Beklenen Kayıp Oranı (EL / EAD %) | `HIGHER_IS_WORSE` | `< 2.5` | `2.5 - < 4.0` | `>= 4.0` |
  | `KRI_STAGE2_SHARE` | IFRS 9 Stage 2 Payı (EAD %) | `HIGHER_IS_WORSE` | `< 8.0` | `8.0 - < 12.0` | `>= 12.0` |
  | `KRI_HIGH_RISK_SHARE` | Yüksek Riskli Derece Payı (B/CCC/D %) | `HIGHER_IS_WORSE` | `< 18.0` | `18.0 - < 25.0` | `>= 25.0` |
  | `KRI_TOP10_CONC` | İlk 10 Müşteri Yoğunlaşması (EAD %) | `HIGHER_IS_WORSE` | `< 40.0` | `40.0 - < 50.0` | `>= 50.0` |
  | `KRI_COLLATERAL_COV` | Teminat Karşılama Oranı (%) | `LOWER_IS_WORSE` | `>= 90.0` | `88.0 - < 90.0` | `< 88.0` |
  | `KRI_DQ_SCORE` | Veri Kalitesi Skoru | `LOWER_IS_WORSE` | `>= 95.0` | `85.0 - < 95.0` | `< 85.0` |
- **Makro Stres Testi Parametreleri (Faz 2):**
  - `Baseline`: `pd_multiplier=1.00`, `lgd_add_on=0.00`, `collateral_haircut=0.00`, `ead_ccf_shock=1.00`
  - `Adverse`: `pd_multiplier=1.65`, `lgd_add_on=0.08`, `collateral_haircut=0.15`, `ead_ccf_shock=1.05`
  - `Severely_Adverse`: `pd_multiplier=2.60`, `lgd_add_on=0.18`, `collateral_haircut=0.30`, `ead_ccf_shock=1.12`
  - Beklenmeyen Kayıp (UL): Basel ASRF tek faktörlü Vasicek modeli (`confidence=0.999`, segment varlık korelasyonu `rho`: Corporate `0.20`, SME `0.12`, Retail_Mortgage `0.15`, Consumer `0.04`, Financial_Institutions `0.24`).
  - Sermaye Etki Oranı: `capital_impact_ratio = ((stressed_el - baseline_el) / (baseline_total_ead * 0.12)) * 100.0`.

---

## 4. AGENTS.md (SSOT) Referansı
- Bu dosyada tanımlanan sabitler ve kurallar, `AGENTS.md` dosyasındaki tek kaynak ajan yönergelerinin ayrılmaz bir parçasıdır. Ajan, aldığı her kararda bu dosyadaki değişmez kısıtlarla çelişmediğini teyit etmek zorundadır.
