# backlog.md — Yarım Kalan İş Kalkanı (Anti-Half-Done Shield)

> [!IMPORTANT] **Anti-Half-Done & Hafif Pano Kuralı**
> - Ne zaman bir görev oturum sonuna kadar yetişmez, engellenir veya yarıda bırakılırsa; nerede kalındığını, nelerin tamamlandığını ve bir sonraki somut kabul kriterini buraya yazmak ZORUNLUDUR.
> - `✅ Tamamlanan Görevler Arşivi (Done)` bölümünde **yalnızca son 8 görev** (her biri 1–2 satır) tutulur; daha eski ve detaylı kayıtlar `reports/PROGRESS.md` dosyasına taşınır (hedef tavan: `<= 150 satır / 15 KB`).

---

## 🚀 Aktif / Yürütülen Görev (In Progress)
*(Şu an üzerinde çalışılan tek odak görevi)*

- **Aktif Görev:** Yok (Faz 1–9 tamamlandı; Faz 8 GitHub Actions CI `52342418889` `success`).
- **Sonraki Odak:** Faz 9 commit'ini `origin/main` dalına pushlayıp CI koşumunu yeşil doğrulamak ve isteğe bağlı Streamlit Community Cloud yayını

---

## 🛑 Yarım Kalan İş / Askıdaki Görevler (Anti-Half-Done Checkpoint)
*(Oturum biterken veya kesinti anında doldurulan alan)*

- **Beklemede Olan Görev:** Yok

<!--
Örnek format:
### [Görev Adı] — Durdurulma Tarihi: YYYY-MM-DD HH:MM
- **Tamamlanan Kısımlar:** Yapılan işlerin özeti ve dosya yolları.
- **Kaldığı Yer & Blokaj:** Hangi fonksiyon/test aşamasında kesildi, neden durdu?
- **Doğrulama Durumu:** Testler geçti mi, hata mesajı var mı?
- **Sonraki Somut Kabul Kriteri (Next Action):** Bir sonraki oturumda yapılacak ilk 1-2 net eylem.
-->

---

## 📋 Bekleyen Görevler (Backlog Items)
*(Öncelik sırasına göre planlanan geliştirmeler)*

- *(Tüm planlanan fazlar tamamlandı.)*

---

## ✅ Tamamlanan Görevler Arşivi (Done)
*(Yalnızca son 8 görev — detaylar ve eskiler `reports/PROGRESS.md` içinde)*

- [x] **[2026-12-28 20:03] Faz 9 — Gerçek Açık Veri Doğrulaması (UCI 30.000 Kredi):** `src/adapters/uci_credit.py` (sızıntısız 70/30 L2 lojistik PD + ETL/KRI/stres/RAROC benchmark), `reports/real_data_validation_report.md` ve `tests/test_uci_real_adapter.py` eklendi; holdout `ROC-AUC=0.7311`, `Gini=0.4622`, `Brier=0.145832`, 30K ETL `99.00 PASS` (9.11 sn), `pytest` 41/41, `ruff` ve `mypy` (39 dosya) temiz geçti.
- [x] **[2026-12-28 19:58] Faz 8 — Basel III RWA/RAROC/EVA, HHI Limitler, Holt KRI Tahmini & 3 Katmanlı Compose:** `src/raroc_capital.py`, `src/concentration_limits.py`, `src/kri_forecasting.py`, 3 yeni FastAPI ucu, `docker-compose.yml` `api` servisi, Dashboard 7. sekme ve `tests/test_phase8_advanced_risk.py` eklendi; Faz 7 CI `52341809198` 3/3 yeşil, `pytest` 39/39, `ruff` ve `mypy` (37 dosya) temiz geçti.
- [x] **[2026-12-28 19:54] Faz 7 — Monte Carlo, IFRS 9 Lifetime ECL, Kök Neden Şelalesi & FastAPI:** `src/monte_carlo.py`, `src/ifrs9_ecl.py`, `src/attribution.py`, `api/main.py` (9 endpoint), Dashboard 6. sekme ve `tests/test_phase7_quant_and_api.py` eklendi; Faz 6 CI `52341228912` 3/3 yeşil, `pytest` 35/35, `ruff` ve `mypy` (33 dosya) temiz geçti.
- [x] **[2026-12-28 19:48] Faz 6 — PostgreSQL Düzeltmesi, Validasyon, Adaptör & Alarmlar:** `sql/{bi_views,kri_queries}.sql` `ROUND(CAST(... AS NUMERIC), n)` ile PostgreSQL 16 uyumlu hale getirildi; `src/model_validation.py` (PSI, IFRS 9 migrasyon, PD backtest), `src/adapters/lending_club.py`, `src/alert_dispatcher.py`, `.streamlit/config.toml` ve Dashboard 5. sekmesi eklendi; `pytest` 31/31, `ruff` ve `mypy` (27 dosya) temiz geçti.
- [x] **[2026-12-28 15:02] Faz 5 — CI, BI/DAX & What-If / Ters Stres Testi:** `.github/workflows/ci.yml` (Ruff/MyPy/pytest/PostgreSQL 16/Docker), `sql/bi_views.sql` (4 görünüm), `bi/powerbi_measures.dax`, `run_what_if_scenario` + `compute_reverse_stress_test` ve Streamlit etkileşimli kaydırıcılar eklendi; `pytest` 26/26, `ruff` ve `mypy` (22 dosya) temiz geçti.
- [x] **[2026-12-28 14:09] Faz 4 — Paketleme, Ekran Görüntüleri ve README:** `src/run_all.py`, `docker/Dockerfile`, `docker-compose.yml`, `.dockerignore`, `docs/screenshots/*.png`, `README.md` (6 zorunlu başlık) ve `tests/test_phase4_packaging.py` eklendi; `pytest` 22/22, `ruff`, `mypy` (21 dosya) ve `docker compose config` temiz geçti (`docker build`: Docker Desktop daemon kapalı olduğu için ölçülmedi).
- [x] **[2026-12-28 13:54] Faz 3 — Rapor Üretici ve Dashboard:** `src/report_generator.py` (Markdown + bağımsız HTML), `dashboard/app.py` (Streamlit + Plotly, 4 sekme, canlı indirme) ve 4 yeni test eklendi; `executive_risk_report.{md,html}` üretildi, `pytest` 19/19 (AppTest dahil), `ruff` ve `mypy` temiz geçti.
- [x] **[2026-12-28 13:47] Faz 2 — KRI ve Stres Testi:** `sql/kri_queries.sql` (5 ANSI SQL sorgusu), `src/kri_engine.py`, `src/stress_test.py` (Basel ASRF Vasicek %99.9) ve 6 yeni test eklendi; 37 KRI (9G/18A/10R), 18 stres sonucu (`Baseline` EL 35.69M → `Severely_Adverse` 110.28M), `pytest` 15/15, `ruff` ve `mypy` temiz geçti.
