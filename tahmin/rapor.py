"""Haftalık "neden tutmadı" özeti: en çok yanılınan 3 durum.

Girdi Isabet tablosu (tarih, lig, pazar, y, Atlas, Nabiz, Kivilcim). Sadece öneri
olan satırlar (uzman eşiği geçti) sayılır. Beklenen isabet = uzmanın ortalama
olasılığı; gerçek = tutma oranı. Fark × seçim sayısı en büyük olanlar yazılır.
"""
import pandas as pd

from .konsey import Ayarlar
from .pazarlar import MODELLER

RENK = {3: "3/3", 2: "2/3", 1: "1/3"}
MIN_SECIM, MIN_FARK = 5, 0.10


def _secimler(df: pd.DataFrame, ayar: Ayarlar) -> pd.DataFrame:
    satir = []
    for r in df.itertuples(index=False):
        u, e = ayar.uzman.get(r.pazar), ayar.esik.get(r.pazar)
        if not u or e is None or pd.isna(r.y):
            continue
        p = getattr(r, u)
        if pd.isna(p) or p < e:
            continue
        oy = sum(1 for m in MODELLER if not pd.isna(getattr(r, m)) and getattr(r, m) >= e)
        satir.append({"lig": r.lig, "pazar": r.pazar, "p": float(p), "y": int(r.y), "renk": RENK[oy],
                      "uzman": u})
    return pd.DataFrame(satir)


def neden_tutmadi(df: pd.DataFrame, ayar: Ayarlar, bitis: pd.Timestamp | None = None,
                  gun: int = 28, adet: int = 3) -> list[str]:
    d = df.copy()
    d["tarih"] = pd.to_datetime(d.tarih, dayfirst=True)
    bitis = bitis or d.tarih.max()
    d = d[(d.tarih > bitis - pd.Timedelta(days=gun)) & (d.tarih <= bitis)]
    s = _secimler(d, ayar)
    if s.empty:
        return []
    adaylar = []
    for anahtar in (["lig", "pazar"], ["pazar", "renk"], ["lig"]):
        for k, g in s.groupby(anahtar):
            n, p, h = len(g), g.p.mean(), g.y.mean()
            if n >= MIN_SECIM and p - h >= MIN_FARK:
                ad = " · ".join(k if isinstance(k, tuple) else (k,))
                adaylar.append(((p - h) * n, ad, p, h, n, g.uzman.mode().iat[0]))
    adaylar.sort(reverse=True)
    out, kullanilan = [], set()
    for skor, ad, p, h, n, u in adaylar:
        if ad in kullanilan:
            continue
        kullanilan.add(ad)
        out.append(f"{ad}: beklenen %{p * 100:.0f}, gerçek %{h * 100:.0f} ({int(h * n)}/{n}) → {u} fazla iyimser")
        if len(out) == adet:
            break
    return out
