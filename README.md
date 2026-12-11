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
