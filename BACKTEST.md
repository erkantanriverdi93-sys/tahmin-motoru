# Backtest özeti (Eylül 2023 – Aralık 2026, 11 lig, 11.874 maç)

Her lig her Pazartesi yeniden eğitildi; maçlar sadece geçmiş veriyle tahmin edildi.

## Başlangıç eşikleri ve uzmanlarla isabet

| Pazar | Uzman | Eşik | Seçim | İsabet | Taban (tüm maçlar) |
|---|---|---|---|---|---|
| KG Var | Kıvılcım | .58 | 3924 | %58,9 | %54,9 |
| KG Yok | Kıvılcım | .58 | 716 | %52,9 | %45,1 |
| İY 1.5 Üst | Nabız | .42 | 2925 | %40,4 | %36,0 |
| İY 2.5 Üst | Nabız | .18 | 2753 | %15,4 | %13,1 |
| MS 2.5 Üst | Atlas | .60 | 3230 | %63,4 | %54,3 |
| MS 3.5 Üst | Atlas | .40 | 2534 | %42,9 | %31,6 |
| MS 4.5 Üst | Nabız | .24 | 2045 | %20,8 | %15,3 |
| MS 5.5 Üst | Nabız | .12 | 2082 | %10,4 | %6,7 |
| MS 6.5 Üst | Nabız | .06 | 1626 | %4,6 | %2,5 |

## Brier (düşük iyi)

| Pazar | Atlas | Nabız | Kıvılcım | Taban |
|---|---|---|---|---|
| KG Var | .2489 | .2502 | .2483 | .2476 |
| İY 1.5 Üst | .2282 | .2336 | .2296 | .2304 |
| İY 2.5 Üst | .1130 | .1152 | .1137 | .1137 |
| MS 2.5 Üst | .2459 | .2493 | .2473 | .2482 |
| MS 3.5 Üst | .2122 | .2154 | .2137 | .2162 |
| MS 4.5 Üst | .1282 | .1302 | .1290 | .1297 |

Piyasa (ortalama oranlardan) MS 2.5 Üst Brier: .2393, yani bahisçi modellerden daha iyi.

## Kâr (sadece MS 2.5 Üst'te oran verisi var)

- EV ≥ %5 filtresiyle oynanan bahisler: ROI yaklaşık −%7.
- %70 isabet sadece MS 2.5 Üst'te, Atlas ≥ .71 ile mümkün (maçların ~%6'sı, isabet %71,1).

## Renk

- Yeşil %36,9, turuncu %34,2, kırmızı %32,3 isabet (tüm pazarlar karışık).

## Şut tabanlı xG (12.12.2026)

football-data CSV'lerindeki şut ve isabetli şut sütunlarıyla maç başı xG tahmini (isabetli şut ×0,34, isabetsiz ×−0,017) Atlas ve Nabız'a %70 ağırlıkla girdi. Kıvılcım bilerek ham golde kaldı.
Backtest 11.2024–12.2026 (11 lig):

| | Önce | Sonra |
|---|---|---|
| Atlas MS 2.5 Üst Brier | .2513 | .2467 |
| Nabız MS 2.5 Üst Brier | .2500 | .2461 |
| Atlas MS 3.5 Üst Brier | .2136 | .2094 |
| MS 2.5 Üst uzman (Atlas ≥ .60) isabet | %61,5 (2161) | %64,4 (1485) |
| MS 3.5 Üst uzman (Atlas ≥ .40) isabet | %40,5 (1741) | %45,5 (1095) |
| MS 4.5 Üst uzman (Nabız ≥ .24) isabet | %21,8 (1300) | %26,2 (645) |
| İY 1.5 Üst uzman (Nabız ≥ .42) isabet | %40,2 (1921) | %40,9 (1367) |
| Atlas MS 2.5 Üst ≥ .71 isabet | %69,5 (637) | %73,4 (248) |

## Denetim birimi (12.12.2026)

Haftalık denetim 11.2024–12.2026 boyunca geriye dönük çalıştırıldı (her hafta son 8 hafta denetlenir, düzeltme sonraki haftaya uygulanır).

- Normal veri: Brier değişimi ±0,0003 içinde. Kalibre sistemlere dokunmuyor.
- Yapay hata (Atlas MS 2.5 Üst +8 puan iyimser): Brier .2456 → .2428. Hata bulunup sınırlı adımlarla düzeltildi (ideal .2412).

## Nabız İY payı (16.12.2026)

Takımın son 8 maçtaki İY gol payı (lig payına 8 golle büzülerek) Nabız'ın İY tahminlerine gürültü ekliyordu: en emin %15'te %48 tahmin edip %43,5 tutturuyordu. Ağu 2025 – Ara 2026 testinde büzülme ağırlığı arttıkça her ölçü iyileşti; en iyisi takım payını hiç kullanmamak (lig payı):

| Nabız | İY 1.5 eşikte (≥.42) | İY 2.5 eşikte (≥.18) | İY 1.5 Brier |
|---|---|---|---|
| Eski (ağırlık 8) | %42,0 (1012) | %17,2 (940) | .2290 |
| Ağırlık 24 | %43,3 (869) | %18,4 (799) | .2273 |
| Ağırlık 60 | %44,7 (796) | %19,9 (707) | .2265 |
| Lig payı (yeni) | **%47,0 (743)** | **%21,6 (676)** | **.2260** |

İY dağılımını Poisson yapmak fark yaratmadı.
