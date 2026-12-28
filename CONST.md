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

---

## 4. AGENTS.md (SSOT) Referansı
- Bu dosyada tanımlanan sabitler ve kurallar, `AGENTS.md` dosyasındaki tek kaynak ajan yönergelerinin ayrılmaz bir parçasıdır. Ajan, aldığı her kararda bu dosyadaki değişmez kısıtlarla çelişmediğini teyit etmek zorundadır.
