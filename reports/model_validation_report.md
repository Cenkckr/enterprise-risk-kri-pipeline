# Model Validasyon ve IFRS 9 Migrasyon Raporu

- **Üretim Zamanı (UTC):** `2026-12-28T16:47:32+00:00`
- **Baseline / Güncel Dönem:** `2025-03-31` → `2026-06-30`
- **Migrasyon Çift Dönemi:** `2026-03-31` → `2026-06-30`

## 1. Popülasyon Kayması (PSI) & PD Backtesting

| Metrik | Değer | Durum |
| --- | ---: | --- |
| PD PSI | 0.2356 | **MODERATE_DRIFT** |
| EAD PSI | 0.0299 | **STABLE** |
| Ortalama Öngörülen PD (%) | 9.69% | — |
| Gerçekleşen Temerrüt Oranı (%) | 4.40% | — |
| Kalibrasyon Farkı (puan) | +5.29 | — |
| Brier Score | 0.008253 | — |
| ROC-AUC / Gini | 1.0 / 1.0 | — |

## 2. IFRS 9 Stage Geçiş Matrisi (%)

| Kaynak \ Hedef | Stage_1 | Stage_2 | Stage_3 |
| --- | ---: | ---: | ---: |
| `Stage_1` | 83.29% | 11.76% | 4.94% |
| `Stage_2` | 84.48% | 13.79% | 1.72% |
| `Stage_3` | 70.59% | 29.41% | 0.00% |
