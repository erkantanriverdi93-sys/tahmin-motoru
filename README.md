# Tahmin motoru

Atlas, Nabız ve Kıvılcım sistemlerinin test edilebilir Python hâli.

| Modül | İçerik |
|---|---|
| `tahmin/atlas.py` | Poisson + Dixon-Coles, zaman ağırlıklı lig verisi |
| `tahmin/nabiz.py` | Son 8 maç formu, negatif binom, takımın ilk yarı payı |
| `tahmin/kivilcim.py` | Ham gol ortalamaları (iç saha / dış saha) |
| `tahmin/konsey.py` | Uzman eşiği, renk (3/3, 2/3, 1), tutar payı, EV < %5 ve "en az @x", maç başına en fazla 2 öneri (KG/İY/MS'den birer), zayıf lig gizleme (≥50 seçimde isabet < %50 ya da ≥30 oranlı seçimde getiri < −%5) |
| `tahmin/kalibrasyon.py` | Pazartesi güncellemesi: Brier ile uzman, kâr/isabet ile eşik (≥50 maç, ≥30 oranlı, ±0,02) |
| `tahmin/sheet.py` | Sheet Hafta L–AN satırları, Model Ayarlari JSON'u, konsey önerileri |
| `tahmin/isimler.py` | Sheet takım adları → football-data adları |
| `tahmin/ogrenme.py` | Kendini yenileme: hata raporu (sistem × pazar × lig sapması, fazla eminlik), lojistik düzeltme (lig kaymasıyla) |
| `tahmin/ayar_arama.py` | Her sistem lig bazında kendi ayarını seçer (Atlas zaman sönümü, Nabız son N maç, Kıvılcım gün penceresi) |
| `tahmin/piyasa.py` | Piyasa görüşü: MS 2.5 oranından beklenen toplam gol; sistemler %70 ağırlıkla buna çekilir (oranlar football-data fixtures.csv'den otomatik) |
| `tahmin/onkontrol.py` | Ön kontrol: motordan önce girdilerdeki hataları bulur, güvenli olanları düzeltir (aşağıya bakın) |
| `tahmin/backtest.py` | Haftalık yeniden eğitimle ileriye dönük test |

Veri: football-data.co.uk (11 lig; ŞL/AL/KL bu kaynakta yok).

```
pip install -e .[test]
python -m tahmin indir --veri data/
python -m tahmin hafta --veri data/ --fikstur hafta.csv --ayarlar ayar.json --cikti cikti/
python -m tahmin backtest --veri data/ --cikti bt/
pytest
```

## Uygulama (`app/index.html`)

Maç Bülteni artifact'ının kaynağı. Sheet'i okur/yazar, oran ekran görüntüsünü okur.
Değişiklik önce burada yapılır, sonra artifact'a yayınlanır.
`tests/test_uygulama.py` uygulamanın eşik, uzman, EV (%5) ve tutar paylarının
motorla aynı olduğunu ve Hafta sütunlarını doğru yerden okuduğunu kontrol eder.

## Kendini yenileme

`python -m tahmin ogren --veri data/ --cikti ogrenme.json` her çalıştırmada (~30 sn):
1. Her lig için sistem ayarlarını son 26 haftada en düşük Brier'e göre seçer.
2. Son 52 haftayı bu ayarlarla ileriye dönük tahmin eder, sonuçlarla karşılaştırır.
3. Nerede yanıldığını raporlar (`ogrenme.hata.csv`, kısa özet ekrana).
4. Hatalardan düzeltme öğrenir; `hafta --ogrenme ogrenme.json` tahminlere uygular.

Backtest (Ağu 2025 – Ara 2026, 8 haftada bir yenileme, 43.317 maç-pazar):
Brier her sistem ve pazarda iyileşti (%0–2,1); yeşil isabet %44,5 → %52,3,
İY 1.5 %40,8 → %46,5, MS 3.5 %41,0 → %45,5, MS 4.5 %21,4 → %28,3 (daha az ama daha isabetli seçim).

## xG ve piyasa (Aralık 2026)

- Atlas ve Nabız hedefte gol yerine %70 xG + %30 gol kullanır (xG yoksa gol). Eyl–Ara 2026: Brier %1,2–1,5 iyi.
- Piyasa: Ağu 2025 – Ara 2026, 4.823 maç, ağırlık 0,7 tüm pazarlarda Brier'i iyileştirdi (MS 2.5'te ~%2,7–3).
- Hepsi birlikte + kendini yenileme (Ağu 2025 – Ara 2026): MS 2.5 %61,9 → %64,5, MS 3.5 %41,0 → %47,1,
  KG Var %58,5 → %60,4, İY 1.5 %40,8 → %46,2, MS 4.5 %21,4 → %25,3; Brier her pazarda en iyi seviyede.
- Not: piyasaya yaklaştıkça "EV ≥ %5" fırsatları azalır; bu beklenen bir durumdur.

## Üst model (Uzman)
`tahmin/ust_model.py`: İY 2.5, MS 2.5 ve MS 4.5 Üst'te üç sistemin olasılığı lojistik ağırlıklarla birleştirilir
(`ogren` her çalıştırmada son 52 haftadan öğrenir, `ogrenme.json` içinde `ust`). Hafta AO–AQ'ya yazılır;
bu pazarlarda öneri kapısını uzman yerine üst model tutar. Test (08.2025–12.2026, 4.813 maç, aynı seçim sayısı):
İY 2.5 %18,5→%22,0, MS 2.5 %64,5→%65,8, MS 4.5 %25,3→%26,6.

## Ön kontrol (hata ayıklayıcı)
`tahmin/onkontrol.py` motordan ayrıdır; `ogren` ve `hafta` her çalıştırmada önce bunu çalıştırır
(`--kontrolsuz` ile kapatılır). Elle: `python -m tahmin kontrol --veri DATA --fikstur hafta.csv --ayarlar ayar.json --denetim denetim.json --ogrenme ogrenme.json`.

| Girdi | Kendisi düzeltir | Sadece uyarır |
|---|---|---|
| Veri CSV'leri | HTML/boş/bozuk dosya → repodaki yedek; imkânsız skor (negatif, >15, İY > MS), çift maç satırı | yedeği olmayan bozuk dosya (kenara alınır), 10 günden eski veri |
| hafta.csv | tarih → gg.aa.yyyy, saat → SS:DD, boşluklar, lig adı yazımı (Premier Lig, Bundesligaa), takım adı tek ve belirgin adaya (Borussia Dortmund → Dortmund) | tanınmayan lig, iki aday arasında kalan takım (Sheffield), ev = deplasman, çift satır, boş satır |
| ayar.json | Türkçe pazar adı, uzman yazımı, "58%"/"0,60" eşik, eksik pazar ve sınır dışı eşik → başlangıç değeri | |
| denetim.json | ±0,40 dışı değer kırpılır, geçersiz anahtar/sayı çıkarılır | |
| ogrenme.json | okunamıyorsa kenara alınır, motor öğrenmesiz çalışır | |

Satır sayısı ve sırası asla değişmez (çıktı Hafta'ya satır satır gider). Maç verisi hiç yoksa
"kritik" olur, motor başlamaz (çıkış kodu 2). Sonuç `cikti/kontrol.json`'a ve ekrana yazılır.
