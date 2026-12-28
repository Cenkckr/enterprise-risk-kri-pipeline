# Faz 2 — KRI Eşik Alarmları ve Stres Testi Raporu

- **Raporlama Dönemi:** `2026-06-30`
- **Stres Testi Çalışma Kimliği (`run_id`):** `STR-20261228T164731Z-69c2f1`
- **Zaman Damgası (UTC):** `2026-12-28T16:47:31+00:00`

## 1. Son Dönem KRI Göstergeleri

| KRI Kodu | Gösterge | Değer | Yeşil | Sarı | Kırmızı | Durum |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `KRI_COLLATERAL_COV` | Teminat Karşılama Oranı (%) | 87.84 | 90.0 | 88.0 | 88.0 | **RED** |
| `KRI_DQ_SCORE` | Veri Kalitesi Skoru | 98.03 | 95.0 | 85.0 | 85.0 | **GREEN** |
| `KRI_EL_RATE` | Beklenen Kayıp Oranı (EL / EAD %) | 4.76 | 2.5 | 2.5 | 4.0 | **RED** |
| `KRI_HIGH_RISK_SHARE` | Yüksek Riskli Derece Payı (B/CCC/D %) | 30.65 | 18.0 | 18.0 | 25.0 | **RED** |
| `KRI_NPL_RATIO` | NPL / Temerrüt Oranı (EAD %) | 6.18 | 3.0 | 3.0 | 5.0 | **RED** |
| `KRI_STAGE2_SHARE` | IFRS 9 Stage 2 Payı (EAD %) | 13.81 | 8.0 | 8.0 | 12.0 | **RED** |
| `KRI_TOP10_CONC` | İlk 10 Müşteri Yoğunlaşması (EAD %) | 45.88 | 40.0 | 40.0 | 50.0 | **AMBER** |

## 2. Tüm Dönemler KRI Eşik İhlalleri (Özet)

- Toplam ihlal kaydı: **28** (`RED`: 10, `AMBER`: 18)

## 3. Stres Testi Sonuçları (Portföy Geneli — `ALL`)

| Senaryo | Toplam EAD | Ağırlıklı PD (%) | Ağırlıklı LGD (%) | EL | UL (Vasicek 99.9%) | EL Oranı (%) | Sermaye Etkisi (%) | Baz'a Göre Ek EL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Baseline` | 750,254,775.63 | 11.52 | 38.20 | 35,690,009.56 | 70,941,580.97 | 4.76 | 0.00 | 0.00 |
| `Adverse` | 787,767,514.41 | 14.90 | 49.94 | 61,944,099.27 | 114,389,229.54 | 7.86 | 29.16 | 26,254,089.71 |
| `Severely_Adverse` | 840,285,348.71 | 19.88 | 63.68 | 110,280,140.01 | 170,236,757.33 | 13.12 | 82.85 | 74,590,130.45 |

## 4. Segment Bazlı Aşırı Olumsuz (`Severely_Adverse`) Kırılımı

| Segment | Toplam EAD | Ağırlıklı PD (%) | Ağırlıklı LGD (%) | EL | UL (99.9%) | EL Oranı (%) | Sermaye Etkisi (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Consumer` | 3,005,010.95 | 19.60 | 83.04 | 470,146.60 | 262,636.74 | 15.65 | 97.61 |
| `Corporate` | 454,130,652.85 | 25.00 | 68.61 | 78,546,395.26 | 92,800,350.80 | 17.30 | 103.77 |
| `Financial_Institutions` | 308,104,534.01 | 12.65 | 54.87 | 21,419,261.26 | 63,937,260.37 | 6.95 | 49.16 |
| `Retail_Mortgage` | 19,809,549.20 | 15.58 | 49.87 | 1,557,709.11 | 2,318,138.93 | 7.86 | 55.67 |
| `SME` | 55,235,601.69 | 19.70 | 76.16 | 8,286,627.78 | 10,918,370.48 | 15.00 | 107.69 |
