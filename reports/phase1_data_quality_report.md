# Faz 1 — Veri Kalite Raporu

- **Çalışma Kimliği (`run_id`):** `ETL-20261228T100408Z-1564a5`
- **Zaman Damgası (UTC):** `2026-12-28T10:04:08+00:00`
- **Kaynak Dosya:** `C:\Users\USER\Desktop\riskboruhatti\data\raw_portfolio.csv`
- **Durum:** **PASS**
- **Kalite Skoru:** **98.03 / 100.00**

## Özet Metrikler

| Metrik | Değer |
| --- | ---: |
| Toplam Ham Satır | 3002 |
| Geçerli (Temiz) Satır | 2988 |
| Karantinaya Alınan Satır | 14 |
| Eksik Değer Sayısı | 3 |
| Aykırı / Sınır Dışı Değer Sayısı | 50 |
| Şema İhlali Sayısı | 0 |
| Tutarlılık İhlali Sayısı | 5 |

## Tespit Edilen Bulgular

| Kontrol Tipi | Önem | Kolon | Etkilenen Satır | Açıklama |
| --- | --- | --- | ---: | --- |
| `MISSING` | `ERROR` | `obligor_id` | 1 | 'obligor_id' kolonunda 1 adet eksik/boş değer bulundu. |
| `MISSING` | `ERROR` | `ead` | 1 | 'ead' kolonunda 1 adet eksik/boş değer bulundu. |
| `MISSING` | `ERROR` | `pd` | 1 | 'pd' kolonunda 1 adet eksik/boş değer bulundu. |
| `DUPLICATE` | `ERROR` | `reporting_date, exposure_id` | 2 | Mükerrer birincil anahtar içeren 2 satır karantinaya alındı. |
| `OUTLIER` | `ERROR` | `ead` | 2 | 'ead' kolonunda 2 alan sınırı ihlali tespit edildi (EAD <= 0). |
| `OUTLIER` | `ERROR` | `pd` | 2 | 'pd' kolonunda 2 alan sınırı ihlali tespit edildi (PD [0, 1] aralığı dışında). |
| `OUTLIER` | `ERROR` | `segment` | 1 | 'segment' kolonunda 1 alan sınırı ihlali tespit edildi (Geçersiz segment kodu). |
| `OUTLIER` | `ERROR` | `internal_rating` | 1 | 'internal_rating' kolonunda 1 alan sınırı ihlali tespit edildi (Geçersiz internal_rating kodu). |
| `CONSISTENCY` | `ERROR` | `days_past_due, ifrs9_stage, is_default` | 3 | DPD >= 90 olup Stage 3 veya temerrüt (is_default=1) olmayan 3 satır. |
| `CONSISTENCY` | `WARN` | `days_past_due, ifrs9_stage` | 2 | 30 <= DPD < 90 olup Stage < 2 olan 2 satır (izleme uyarısı). |
| `OUTLIER` | `WARN` | `ead` | 44 | 'ead' için istatistiksel üst çit (8,123,037.1050) üzerinde 44 aykırı değer tespit edildi (karantinaya alınmadı). |
