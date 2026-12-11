import sys
from pathlib import Path

import pandas as pd

from tahmin.backtest import brier_tablosu, haftalik_kalibrasyon, konsey_sec, rapor, tahminler
from tahmin.veri import hepsini_oku

veri = Path(sys.argv[1])
cikti = Path(sys.argv[2]); cikti.mkdir(parents=True, exist_ok=True)
df = hepsini_oku(veri)
t = tahminler(df, "2023-09-01")
t.to_parquet(cikti / "tahminler.parquet") if False else t.to_pickle(cikti / "tahminler.pkl")
print("maç-pazar satırı:", len(t))
pd.set_option("display.width", 200)
print("\nBRIER (düşük iyi)\n", brier_tablosu(t).round(4))
sabit = konsey_sec(t)
g, r = rapor(sabit)
print("\nSABİT BAŞLANGIÇ AYARLARI\n", g.round(3), "\n", r.round(3))
ak = haftalik_kalibrasyon(t)
kal = konsey_sec(t, ak)
g2, r2 = rapor(kal)
print("\nHAFTALIK KALİBRASYONLU\n", g2.round(3), "\n", r2.round(3))
son = ak[max(ak)]
print("\nSon ayarlar:", son)
sabit.to_pickle(cikti / "secim_sabit.pkl"); kal.to_pickle(cikti / "secim_kal.pkl")
