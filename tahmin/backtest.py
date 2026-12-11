"""İleriye dönük (walk-forward) backtest: her lig her Pazartesi yeniden eğitilir,
o haftanın maçları sadece geçmiş veriyle tahmin edilir."""
import numpy as np
import pandas as pd

from .kalibrasyon import guncelle
from .konsey import Ayarlar, EV_ESIK, degerlendir
from .motor import Motor
from .piyasa import piyasa_olasiligi
from .pazarlar import MODELLER, PAZARLAR


def gerceklesen(r) -> dict:
    t = r.evg + r.depg
    iy = r.eviy + r.depiy if pd.notna(r.eviy) else np.nan
    kg = int(r.evg > 0 and r.depg > 0)
    out = {"KG Var": kg, "KG Yok": 1 - kg}
    for k in (2, 3, 4, 5, 6):
        out[f"MS {k}.5 Ust"] = int(t > k)
    out["IY 1.5 Ust"] = np.nan if np.isnan(iy) else int(iy > 1)
    out["IY 2.5 Ust"] = np.nan if np.isnan(iy) else int(iy > 2)
    return out


def tahminler(df: pd.DataFrame, baslangic, ayarlar: dict | None = None, bitis=None, piyasa: bool = True) -> pd.DataFrame:
    """Her maç-pazar için bir satır: üç modelin olasılığı, sonuç ve (varsa) oran."""
    satirlar = []
    df = df.copy()
    df["hafta"] = df.tarih.dt.to_period("W-SUN").dt.start_time
    for lig, ld in df.groupby("lig"):
        sec = ld[ld.tarih >= baslangic]
        if bitis is not None:
            sec = sec[sec.tarih < bitis]
        for hafta, hd in sec.groupby("hafta"):
            motor = Motor((ayarlar or {}).get(lig)).fit(ld, hafta)
            for r in hd.itertuples():
                t = motor.tahmin(r.ev, r.dep, piyasa_olasiligi(r.ust25_oran, r.alt25_oran) if piyasa else None)
                y = gerceklesen(r)
                for p in PAZARLAR:
                    satirlar.append({
                        "tarih": r.tarih, "hafta": hafta, "lig": lig, "ev": r.ev, "dep": r.dep,
                        "pazar": p, "y": y[p],
                        **{m: (t[m] or {}).get(p, np.nan) for m in MODELLER},
                        "oran": r.ust25_oran if p == "MS 2.5 Ust" else np.nan,
                    })
    return pd.DataFrame(satirlar)


def konsey_sec(t: pd.DataFrame, ayar_haftalik: dict | None = None, sabit: Ayarlar | None = None) -> pd.DataFrame:
    """Konsey önerilerini çıkarır. ayar_haftalik: {hafta: Ayarlar}."""
    out = []
    for (hafta, ev, dep), g in t.groupby(["hafta", "ev", "dep"], sort=False):
        ayar = (ayar_haftalik or {}).get(hafta, sabit or Ayarlar())
        olas = {m: {r.pazar: getattr(r, m) for r in g.itertuples() if not np.isnan(getattr(r, m))} or None
                for m in MODELLER}
        y = dict(zip(g.pazar, g.y))
        oran = dict(zip(g.pazar, g.oran))
        oranlar = {k: v for k, v in oran.items() if not np.isnan(v)}
        for o in degerlendir(olas, ayar, oranlar):
            out.append({"hafta": hafta, "lig": g.lig.iloc[0], "ev": ev, "dep": dep, "pazar": o.pazar,
                        "uzman": o.uzman, "p": o.olasilik, "oy": o.oy, "renk": o.renk,
                        "y": y[o.pazar], "oran": o.oran, "ev_deger": o.ev_deger, "deger_yok": o.deger_yok})
    return pd.DataFrame(out)


def haftalik_kalibrasyon(t: pd.DataFrame, pencere_hafta: int = 26) -> dict:
    """Her Pazartesi son N haftanın sonuçlarıyla Ayarlar günceller (ileriye dönük)."""
    ayar = Ayarlar()
    sonuc = {}
    haftalar = sorted(t.hafta.unique())
    for h in haftalar:
        gecmis = t[(t.hafta < h) & (t.hafta >= h - pd.Timedelta(weeks=pencere_hafta))].dropna(subset=["y"])
        if len(gecmis):
            ayar, _ = guncelle(gecmis, ayar)
        sonuc[h] = Ayarlar(dict(ayar.uzman), dict(ayar.esik))
    return sonuc


def rapor(secim: pd.DataFrame) -> pd.DataFrame:
    s = secim.dropna(subset=["y"]).copy()
    s["kar"] = np.where(s.oran.notna() & ~s.deger_yok.astype(bool),
                        np.where(s.y == 1, s.oran - 1, -1.0), np.nan)
    g = s.groupby(["pazar"]).agg(secim=("y", "size"), isabet=("y", "mean"),
                                 oranli_bahis=("kar", "count"), kar_birim=("kar", "sum"))
    g["roi"] = g.kar_birim / g.oranli_bahis.replace(0, np.nan)
    renk = s.groupby("renk").agg(secim=("y", "size"), isabet=("y", "mean"))
    return g, renk


def brier_tablosu(t: pd.DataFrame) -> pd.DataFrame:
    d = t.dropna(subset=["y"] + MODELLER)
    return d.groupby("pazar").apply(
        lambda g: pd.Series({m: float(np.mean((g[m] - g.y) ** 2)) for m in MODELLER}
                            | {"Taban": float(np.mean((g.y.mean() - g.y) ** 2)), "n": len(g)}),
        include_groups=False)
