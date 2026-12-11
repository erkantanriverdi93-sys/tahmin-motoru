"""Her sistem kendi ayarını lig bazında seçer: aday ayarlarla son dönemi ileriye dönük
tahmin eder, Brier'i en düşük olanı alır. Varsayılandan belirgin iyi değilse varsayılan kalır."""
import numpy as np
import pandas as pd

from .atlas import Atlas
from .backtest import gerceklesen
from .kivilcim import Kivilcim
from .nabiz import Nabiz
from .pazarlar import HAFTA_PAZARLAR

ADAYLAR = {
    "Atlas": (Atlas, "xi", [0.001, 0.0019, 0.0035]),
    "Nabiz": (Nabiz, "son_n", [6, 8, 12]),
    "Kivilcim": (Kivilcim, "gun", [200, 300, 450]),
}
VARSAYILAN = {"Atlas": 0.0019, "Nabiz": 8, "Kivilcim": 300}
MIN_IYILESME = 0.002  # Brier'de en az %0,2 iyi olmalı


def _brier(Model, deger, ad, lig_df, baslangic, bitis):
    kayip, n = 0.0, 0
    d = lig_df[(lig_df.tarih >= baslangic) & (lig_df.tarih < bitis)].copy()
    d["hafta"] = d.tarih.dt.to_period("W-SUN").dt.start_time
    for hafta, hd in d.groupby("hafta"):
        m = Model(**{ad: deger}).fit(lig_df, hafta)
        for r in hd.itertuples():
            t = m.tahmin(r.ev, r.dep)
            if not t:
                continue
            y = gerceklesen(r)
            for p in HAFTA_PAZARLAR:
                if not np.isnan(y[p]):
                    kayip += (t[p] - y[p]) ** 2
                    n += 1
    return kayip / n if n else np.nan


def lig_ayari(lig_df: pd.DataFrame, tarih: pd.Timestamp, hafta: int = 26) -> dict:
    """{"Atlas": {"xi": ..}, "Nabiz": {"son_n": ..}, "Kivilcim": {"gun": ..}}"""
    bas = tarih - pd.Timedelta(weeks=hafta)
    out = {}
    for sistem, (Model, ad, degerler) in ADAYLAR.items():
        b = {v: _brier(Model, v, ad, lig_df, bas, tarih) for v in degerler}
        b0 = b[VARSAYILAN[sistem]]
        en = min(b, key=lambda v: b[v] if not np.isnan(b[v]) else 9)
        secilen = en if (not np.isnan(b0) and b[en] < b0 * (1 - MIN_IYILESME)) else VARSAYILAN[sistem]
        out[sistem] = {ad: secilen}
    return out
