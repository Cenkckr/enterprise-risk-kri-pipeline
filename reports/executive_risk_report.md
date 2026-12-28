# Kurumsal Risk, KRI ve Stres Testi Yönetim Raporu (2026-06-30)

- **Raporlama Dönemi:** `2026-06-30`
- **Üretim Zamanı (UTC):** `2026-12-28T16:47:32+00:00`

## 1. Yönetici Özeti

| Metrik | Değer |
| --- | --- |
| Toplam EAD | 750,254,775.63 (500 pozisyon) |
| Beklenen Kayıp (EL) | 35,690,009.56 (4.76%) |
| NPL / Temerrüt Oranı | 6.18% |
| Ağırlıklı PD / LGD | 11.52% / 38.20% |
| KRI Alarm Dağılımı | 5 RED / 1 AMBER / 1 GREEN |
| Dönem Aktif İhlal / Tarihsel | 6 / 28 |
| Veri Kalitesi Skoru | **98.03 (PASS)** — 14 karantina |

## 2. KRI Trafik Işığı Karnesi ve Çeyreklik Trend

| KRI Kodu | Gösterge | Değer | Önceki | QoQ | Eşik (G/A/R) | Durum |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `KRI_COLLATERAL_COV` | Teminat Karşılama Oranı (%) | 87.84 | 88.97 | -1.13 | 90.0 / 88.0 / 88.0 | **RED** |
| `KRI_DQ_SCORE` | Veri Kalitesi Skoru | 98.03 | ölçülmedi | ölçülmedi | 95.0 / 85.0 / 85.0 | **GREEN** |
| `KRI_EL_RATE` | Beklenen Kayıp Oranı (EL / EAD %) | 4.76 | 3.26 | +1.50 | 2.5 / 2.5 / 4.0 | **RED** |
| `KRI_HIGH_RISK_SHARE` | Yüksek Riskli Derece Payı (B/CCC/D %) | 30.65 | 22.29 | +8.36 | 18.0 / 18.0 / 25.0 | **RED** |
| `KRI_NPL_RATIO` | NPL / Temerrüt Oranı (EAD %) | 6.18 | 3.77 | +2.41 | 3.0 / 3.0 / 5.0 | **RED** |
| `KRI_STAGE2_SHARE` | IFRS 9 Stage 2 Payı (EAD %) | 13.81 | 9.49 | +4.32 | 8.0 / 8.0 / 12.0 | **RED** |
| `KRI_TOP10_CONC` | İlk 10 Müşteri Yoğunlaşması (EAD %) | 45.88 | 45.91 | -0.03 | 40.0 / 40.0 / 50.0 | **AMBER** |

## 3. Aktif KRI Eşik İhlalleri

| KRI Kodu | Gösterge | Değer | Yön | Durum |
| --- | --- | ---: | --- | --- |
| `KRI_COLLATERAL_COV` | Teminat Karşılama Oranı (%) | 87.84 | `LOWER_IS_WORSE` | **RED** |
| `KRI_EL_RATE` | Beklenen Kayıp Oranı (EL / EAD %) | 4.76 | `HIGHER_IS_WORSE` | **RED** |
| `KRI_HIGH_RISK_SHARE` | Yüksek Riskli Derece Payı (B/CCC/D %) | 30.65 | `HIGHER_IS_WORSE` | **RED** |
| `KRI_NPL_RATIO` | NPL / Temerrüt Oranı (EAD %) | 6.18 | `HIGHER_IS_WORSE` | **RED** |
| `KRI_STAGE2_SHARE` | IFRS 9 Stage 2 Payı (EAD %) | 13.81 | `HIGHER_IS_WORSE` | **RED** |
| `KRI_TOP10_CONC` | İlk 10 Müşteri Yoğunlaşması (EAD %) | 45.88 | `HIGHER_IS_WORSE` | **AMBER** |

## 4. Stres Testi Sonuçları (Portföy Geneli — `ALL`)

| Senaryo | Toplam EAD | Ağ. PD (%) | Ağ. LGD (%) | EL | UL (99.9%) | EL Oranı (%) | Sermaye Etkisi (%) | Baz'a Göre Ek EL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Baseline` | 750,254,775.63 | 11.52 | 38.20 | 35,690,009.56 | 70,941,580.97 | 4.76 | 0.00 | 0.00 |
| `Adverse` | 787,767,514.41 | 14.90 | 49.94 | 61,944,099.27 | 114,389,229.54 | 7.86 | 29.16 | 26,254,089.71 |
| `Severely_Adverse` | 840,285,348.71 | 19.88 | 63.68 | 110,280,140.01 | 170,236,757.33 | 13.12 | 82.85 | 74,590,130.45 |

### Aşırı Olumsuz (`Severely_Adverse`) Segment Kırılımı

| Segment | Toplam EAD | EL | UL (99.9%) | EL Oranı (%) | Sermaye Etkisi (%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `Consumer` | 3,005,010.95 | 470,146.60 | 262,636.74 | 15.65 | 97.61 |
| `Corporate` | 454,130,652.85 | 78,546,395.26 | 92,800,350.80 | 17.30 | 103.77 |
| `Financial_Institutions` | 308,104,534.01 | 21,419,261.26 | 63,937,260.37 | 6.95 | 49.16 |
| `Retail_Mortgage` | 19,809,549.20 | 1,557,709.11 | 2,318,138.93 | 7.86 | 55.67 |
| `SME` | 55,235,601.69 | 8,286,627.78 | 10,918,370.48 | 15.00 | 107.69 |

## 5. Segment Risk Kırılımı

| Segment | Pozisyon | Toplam EAD | Ağ. PD (%) | Ağ. LGD (%) | EL | EL Oranı (%) | NPL (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Corporate` | 150 | 405,473,797.19 | 15.56 | 43.11 | 28,054,352.73 | 6.92 | 10.08 |
| `Financial_Institutions` | 54 | 275,093,333.94 | 6.47 | 29.37 | 5,190,307.76 | 1.89 | 1.37 |
| `SME` | 118 | 49,317,501.51 | 7.61 | 50.66 | 1,913,269.48 | 3.88 | 1.87 |
| `Retail_Mortgage` | 86 | 17,687,097.50 | 8.72 | 24.37 | 376,203.79 | 2.13 | 4.05 |
| `Consumer` | 92 | 2,683,045.49 | 9.86 | 63.03 | 155,875.80 | 5.81 | 4.87 |

## 6. Veri Kalitesi ve Karantina Özeti

- **Son ETL Çalışması:** `ETL-20261228T164731Z-efb35b` (`2026-12-28T16:47:31+00:00`)
- **Satır Dağılımı:** Toplam 3002 | Temiz 2988 | Karantina 14
- **Kalite Skoru / Durum:** **98.03** (`PASS`)

| Kontrol Tipi | Önem | Kolon | Etkilenen Satır | Açıklama |
| --- | --- | --- | ---: | --- |
| `CONSISTENCY` | `ERROR` | `days_past_due, ifrs9_stage, is_default` | 3 | DPD >= 90 olup Stage 3 veya temerrüt (is_default=1) olmayan 3 satır. |
| `DUPLICATE` | `ERROR` | `reporting_date, exposure_id` | 2 | Mükerrer birincil anahtar içeren 2 satır karantinaya alındı. |
| `OUTLIER` | `ERROR` | `ead` | 2 | 'ead' kolonunda 2 alan sınırı ihlali tespit edildi (EAD <= 0). |
| `OUTLIER` | `ERROR` | `pd` | 2 | 'pd' kolonunda 2 alan sınırı ihlali tespit edildi (PD [0, 1] aralığı dışında). |
| `MISSING` | `ERROR` | `obligor_id` | 1 | 'obligor_id' kolonunda 1 adet eksik/boş değer bulundu. |
| `MISSING` | `ERROR` | `ead` | 1 | 'ead' kolonunda 1 adet eksik/boş değer bulundu. |
| `MISSING` | `ERROR` | `pd` | 1 | 'pd' kolonunda 1 adet eksik/boş değer bulundu. |
| `OUTLIER` | `ERROR` | `segment` | 1 | 'segment' kolonunda 1 alan sınırı ihlali tespit edildi (Geçersiz segment kodu). |
| `OUTLIER` | `ERROR` | `internal_rating` | 1 | 'internal_rating' kolonunda 1 alan sınırı ihlali tespit edildi (Geçersiz internal_rating kodu). |
| `OUTLIER` | `WARN` | `ead` | 44 | 'ead' için istatistiksel üst çit (8,123,037.1050) üzerinde 44 aykırı değer tespit edildi (karantinaya alınmadı). |
| `CONSISTENCY` | `WARN` | `days_past_due, ifrs9_stage` | 2 | 30 <= DPD < 90 olup Stage < 2 olan 2 satır (izleme uyarısı). |
