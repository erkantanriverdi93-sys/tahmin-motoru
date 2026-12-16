"""Pazartesi kalibrasyonu: Brier ve kâra göre uzman ve eşik güncellemesi.

Kurallar: pazar başına en az 50 maç (uzman seçimi için) ve en az 30 oranlı
seçim (kâr kullanımı için); eşik haftada en fazla ±0,02 değişir.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .konsey import Ayarlar, EV_ESIK
from .pazarlar import MODELLER, PAZARLAR

MIN_MAC = 50
MIN_ORANLI = 30
MAX_ADIM = 0.02
HEDEF_ISABET = 0.70
HISTEREZIS = 0.0  # Brier'de daha iyi olan uzman olur (yalnızca isabet karşılaştırılamazsa)
# 👑 kuralı (Erkan, 16.12.2026): aynı eşikte uzmandan daha çok tutturan sistem uzman olur.
# Uzman 2–3 günde bir yenilenir; eşik yalnızca haftalık çalıştırmada değişir.
TAC_MIN_SECIM = 20      # adayın en az bu kadar seçimi olmalı
TAC_FARK = 0.01         # isabet farkı en az 1 puan (gürültüyle gidip gelmesin)
TAC_BRIER_TOLERANS = 0.03  # adayın Brier'i uzmandan en fazla %3 kötü olabilir


@dataclass
class Degisiklik:
    pazar: str
    eski_uzman: str
    yeni_uzman: str
    eski_esik: float
    yeni_esik: float
    brier: dict
    n: int
    not_: str


def brier(p: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def _secim_skoru(p, y, oran, esik):
    """Eşikteki seçimlerin isabeti, kârı ve sayısı."""
    s = p >= esik
    n = int(s.sum())
    if n == 0:
        return 0.0, 0.0, 0, 0
    isabet = float(y[s].mean())
    o = oran[s]
    oranli = ~np.isnan(o)
    deger = oranli & (p[s] * np.nan_to_num(o) - 1 >= EV_ESIK)
    kar = float(np.sum(np.where(y[s][deger] == 1, o[deger] - 1, -1.0)))
    return isabet, kar, n, int(deger.sum())


def _tac(d: pd.DataFrame, y: np.ndarray, b: dict, mevcut: str, esik: float) -> tuple[str, bool]:
    """Aynı eşikte en çok tutturan sistem (👑). Uzmandan en az TAC_FARK iyi, en az TAC_MIN_SECIM seçimli
    ve Brier'i çok kötü değilse uzman olur."""
    def isabet(m):
        s = d[m].to_numpy(float) >= esik
        return (float(y[s].mean()) if s.sum() else np.nan), int(s.sum())
    h0, n0 = isabet(mevcut)
    taban = h0 if n0 >= 10 else float(y.mean())
    en_iyi, fark = mevcut, 0.0
    for m in MODELLER:
        if m == mevcut:
            continue
        h, n = isabet(m)
        if n >= TAC_MIN_SECIM and h - taban >= TAC_FARK and b[m] <= b[mevcut] * (1 + TAC_BRIER_TOLERANS) \
                and h - taban > fark:
            en_iyi, fark = m, h - taban
    return en_iyi, en_iyi != mevcut


def guncelle(sonuclar: pd.DataFrame, ayar: Ayarlar, esik_ayarla: bool = True) -> tuple[Ayarlar, list[Degisiklik]]:
    """sonuclar: her satır bir maç-pazar; kolonlar: pazar, y (1/0), Atlas, Nabiz, Kivilcim, oran."""
    yeni = Ayarlar(dict(ayar.uzman), dict(ayar.esik))
    log = []
    for pazar in PAZARLAR:
        d = sonuclar[sonuclar.pazar == pazar].dropna(subset=MODELLER)
        if len(d) < MIN_MAC:
            continue
        y = d.y.to_numpy(float)
        b = {m: brier(d[m].to_numpy(float), y) for m in MODELLER}
        uz = min(b, key=b.get)
        mevcut = ayar.uzman[pazar]
        # önce isabet: aynı eşikte daha çok tutturan sistem uzman olur
        uz_tac, neden_tac = _tac(d, y, b, mevcut, float(ayar.esik[pazar]))
        if neden_tac:
            uz = uz_tac
        else:
            e_ = float(ayar.esik[pazar])
            karsilastirilabilir = (d[mevcut].to_numpy(float) >= e_).sum() >= TAC_MIN_SECIM
            if karsilastirilabilir or b[uz] > b[mevcut] * (1 - HISTEREZIS):
                uz = mevcut
        p = d[uz].to_numpy(float)
        oran = d.oran.to_numpy(float) if "oran" in d else np.full(len(d), np.nan)
        e0 = round(float(ayar.esik[pazar]), 3)
        adaylar = sorted({round(float(x), 3) for x in np.arange(e0 - MAX_ADIM, e0 + MAX_ADIM + 1e-9, 0.005)} | {e0})
        skor = {e: _secim_skoru(p, y, oran, e) for e in adaylar}
        oranli_yeter = skor[e0][3] >= MIN_ORANLI

        taban = float(y.mean())

        def puan(e):
            isabet, kar, n, _ = skor[e]
            if n < 10:
                return -1e9
            if oranli_yeter:
                return kar
            # oran yoksa: tabana göre isabet artışının z skoru (seçicilik + hacim dengesi)
            return (isabet - taban) * np.sqrt(n) / np.sqrt(max(taban * (1 - taban), 1e-6))

        en_iyi = max(adaylar, key=puan) if esik_ayarla else e0
        yeni.uzman[pazar] = uz
        yeni.esik[pazar] = round(float(np.clip(en_iyi, e0 - MAX_ADIM, e0 + MAX_ADIM)), 3)
        if uz != ayar.uzman[pazar] or abs(yeni.esik[pazar] - e0) > 1e-9:
            log.append(Degisiklik(pazar, ayar.uzman[pazar], uz, e0, yeni.esik[pazar], b, len(d),
                                  ("👑 isabet; " if neden_tac else "") + ("kar" if oranli_yeter else "isabet artisi")))
    return yeni, log
