# backlog.md — Yarım Kalan İş Kalkanı (Anti-Half-Done Shield)

> [!IMPORTANT] **Anti-Half-Done & Hafif Pano Kuralı**
> - Ne zaman bir görev oturum sonuna kadar yetişmez, engellenir veya yarıda bırakılırsa; nerede kalındığını, nelerin tamamlandığını ve bir sonraki somut kabul kriterini buraya yazmak ZORUNLUDUR.
> - `✅ Tamamlanan Görevler Arşivi (Done)` bölümünde **yalnızca son 8 görev** (her biri 1–2 satır) tutulur; daha eski ve detaylı kayıtlar `reports/PROGRESS.md` dosyasına taşınır (hedef tavan: `<= 150 satır / 15 KB`).

---

## 🚀 Aktif / Yürütülen Görev (In Progress)
*(Şu an üzerinde çalışılan tek odak görevi)*

- **Aktif Görev:** Yok (Faz 1 ETL ve Veri Kalitesi tamamlandı).
- **Sonraki Odak:** Faz 2 — KRI Eşik Alarmları (`sql/kri_queries.sql`) ve Stres Testi Simülasyonu (`src/stress_test.py`)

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

- [ ] 1. Faz 2: KRI eşik alarmları (`sql/kri_queries.sql`) ve stres testi simülasyonu (`src/stress_test.py`)
- [ ] 2. Faz 3: Otomatik rapor üretici (`src/report_generator.py`) ve Streamlit yönetim paneli (`dashboard/app.py`)
- [ ] 3. Faz 4: Docker paketleme (`docker/Dockerfile`), `README.md` (6 zorunlu başlık) ve tam doğrulama

---

## ✅ Tamamlanan Görevler Arşivi (Done)
*(Yalnızca son 8 görev — detaylar ve eskiler `reports/PROGRESS.md` içinde)*

- [x] **[2026-12-28 13:04] Faz 1 — ETL ve Veri Kalitesi:** `sql/schema.sql`, `src/{config,db,data_generator,quality_checks,etl}.py` ve `tests/` kuruldu; 3002 satır → 2988 temiz / 14 karantina (`quality_score=98.03`, `PASS`), `pytest` 9/9, `ruff` ve `mypy` temiz geçti.
- [x] **[2026-12-28 12:27] Proje başlangıç kurulumu:** `AGENTS.md` (SSOT), `GEMINI.md`/`CLAUDE.md` yönlendiricileri, `CONST.md`, `notes.md`, `backlog.md`, `backlog-log.md`, `reports/` ve yerel Git deposu oluşturuldu.
