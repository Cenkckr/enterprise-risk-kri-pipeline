# Gerçek Açık Veri Doğrulama Raporu — UCI Default of Credit Card Clients (30.000 Kredi)

- **Çalışma Zamanı (UTC):** `2026-12-28T17:03:00+00:00`
- **Kaynak:** https://archive.ics.uci.edu/static/public/350/default+of+credit+card+clients.zip (Yeh & Lien, 2009)
- **Toplam Gerçek Kayıt:** **30,000**

## 1. Sızıntısız (Leakage-Free) Holdout PD Kalibrasyonu (%70/%30)

| Metrik | Holdout Değeri |
| --- | ---: |
| Eğitim / Holdout Satır Sayısı | 21,000 / 9,000 |
| Ortalama Öngörülen PD (%) | 22.13% |
| Gerçekleşen Temerrüt Oranı (%) | 22.73% |
| Kalibrasyon Farkı (puan) | -0.60 |
| Brier Score | 0.145832 |
| **ROC-AUC (Out-of-Sample)** | **0.7311** |
| **Gini Katsayısı** | **0.4622** |

## 2. ETL & Veri Kalitesi Sonuçları (30.000 Gerçek Satır)

| Metrik | Ölçülen Değer |
| --- | ---: |
| Toplam / Temiz / Karantina | 30,000 / 30,000 / 0 |
| İstatistiksel Aykırı / Domain İhlali | 573 |
| Tutarlılık Uyarısı/İhlali | 0 |
| Kalite Skoru / Durum | **99.00** (`PASS`) |

## 3. Gerçek Veri KRI & Stres Testi Özeti

- **KRI Dağılımı:** 2 `GREEN`, 2 `AMBER`, 3 `RED`

| Senaryo | Toplam EAD | Ağ. PD (%) | EL | UL (Vasicek 99.9%) | EL Oranı (%) | Sermaye Etkisi (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `Baseline` | 5,024,529,680.00 | 29.86 | 787,260,851.18 | 711,693,982.98 | 15.67 | 0.00 |
| `Adverse` | 5,275,756,164.00 | 40.71 | 1,355,891,859.68 | 1,022,991,541.44 | 25.70 | 94.31 |
| `Severely_Adverse` | 5,627,473,241.60 | 53.13 | 2,262,785,784.02 | 1,244,804,127.47 | 40.21 | 244.72 |

## 4. Basel III RWA / RAROC & Performans Ölçümü

- **Toplam RWA:** 9,768,802,467.29 (Yoğunluk: 194.42%)
- **CET1 Oranı:** 6.17% | **RAROC:** -33.86%

| Aşama | Süre (sn) |
| --- | ---: |
| Veri Okuma & PD Modeli (70/30) | 1.91 |
| ETL & SQLite Yükleme (30.000 satır) | 1.12 |
| KRI SQL Hesaplama | 0.13 |
| Stres Testi (3 senaryo × 30.000 satır) | 2.85 |
| Basel III RWA / RAROC | 0.79 |
| **Toplam Duvar Saati Süresi** | **9.11** |
