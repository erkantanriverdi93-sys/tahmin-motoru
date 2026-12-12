"""Denetim birimi: üç sistemin gerçek sonuçlarını bağımsız olarak denetler.

Her hafta Isabet tablosundaki (sistemlerin o gün gerçekten söylediği olasılıklar ve
sonuçlar) son haftalara bakar ve her sistem × pazar (yeterli veri varsa × lig ve
olasılık bandı) için:

1. Teşhis: tuttu sayısı beklenenden ne kadar saptı? z = (gerçek − beklenen) / std.
   |z| < 2 ise sapma şans sayılır ve hiçbir şey değişmez (6 seçimde 3 tutması gibi).
2. Kaynak: sapma en çok hangi lig / olasılık bandında? En büyük katkıyı yapan
   dilim "neden" olarak yazılır.
3. Geçmişte test: önerilen düzeltme (logit kaydırma) eski 2/3 veride bulunur,
   yeni 1/3 veride denenir. Brier iyileşmiyorsa uygulanmaz, "izleniyor" denir.
4. Sınırlı uygulama: haftada en fazla ±0,10, toplamda ±0,40 logit (olasılıkta
   kabaca ±2,5 ve ±10 puan). Gerekçesiz kalan eski düzeltmeler yavaşça sönümlenir.

Çıktı denetim.json: {"tarih", "duzeltme": {"Atlas|MS 2.5 Ust|*": b, ...},
"bulgular": [Türkçe satırlar], "kayit": [Sheet 'Denetim' satırları]}.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from .isimler import lig_esle
from .pazarlar import MODELLER

PZ_AD = {"KG Var": "KG Var", "KG Yok": "KG Yok", "IY 1.5 Ust": "İY 1.5 Üst", "IY 2.5 Ust": "İY 2.5 Üst",
         "MS 2.5 Ust": "MS 2.5 Üst", "MS 3.5 Ust": "MS 3.5 Üst", "MS 4.5 Ust": "MS 4.5 Üst",
         "MS 5.5 Ust": "MS 5.5 Üst", "MS 6.5 Ust": "MS 6.5 Üst"}
SIS_AD = {"Atlas": "Atlas", "Nabiz": "Nabız", "Kivilcim": "Kıvılcım"}

MIN_N = 40          # düzeltme için en az tahmin (sistem × pazar)
MIN_N_LIG = 30      # lig dilimi için
Z_ESIK = 2.0        # şans / gerçek sapma sınırı
ADIM = 0.10         # haftalık en fazla değişim (logit)
TAVAN = 0.40        # toplam en fazla düzeltme (logit)
SONUM = 0.5         # gerekçesi kalmayan düzeltme her hafta yarıya iner
RIDGE = 30.0        # küçük örneklerde düzeltmeyi sıfıra çeker


def _logit(p):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def _sig(x):
    return 1 / (1 + np.exp(-x))


def kaydir(p: float, b: float) -> float:
    if not b or p is None or (isinstance(p, float) and math.isnan(p)):
        return p
    return float(_sig(_logit(p) + b))


def _z(p: np.ndarray, y: np.ndarray) -> float:
    v = float(np.sum(p * (1 - p)))
    return float((y.sum() - p.sum()) / math.sqrt(v)) if v > 0 else 0.0


def _sans_ihtimali(z: float) -> float:
    """İki yönlü: bu büyüklükte sapmanın tamamen şansla görülme ihtimali."""
    return float(math.erfc(abs(z) / math.sqrt(2)))


def _fit_b(p: np.ndarray, y: np.ndarray) -> float:
    """Logit kaydırma b: Σ(y − σ(logit p + b)) = 0, ridge ile sıfıra çekilmiş (Newton)."""
    z, b = _logit(p), 0.0
    for _ in range(25):
        q = _sig(z + b)
        g = float(np.sum(y - q)) - RIDGE * b * 0.25
        h = float(np.sum(q * (1 - q))) + RIDGE * 0.25
        b += g / h
    return float(np.clip(b, -TAVAN, TAVAN))


def _brier(p, y):
    return float(np.mean((np.asarray(p) - np.asarray(y)) ** 2))


def _gecmiste_dene(d: pd.DataFrame, m: str) -> tuple[float, float, float] | None:
    """Eski 2/3'te b'yi bul, yeni 1/3'te dene. Döner (b, brier_once, brier_sonra)."""
    d = d.sort_values("tarih")
    k = int(len(d) * 2 / 3)
    eski, yeni = d.iloc[:k], d.iloc[k:]
    if len(eski) < 20 or len(yeni) < 10:
        return None
    b = _fit_b(eski[m].to_numpy(float), eski.y.to_numpy(float))
    p = yeni[m].to_numpy(float)
    return b, _brier(p, yeni.y), _brier(_sig(_logit(p) + b), yeni.y)


def _band(p: float) -> str:
    return "yüksek güven" if p >= 0.6 else ("orta" if p >= 0.35 else "düşük")


def _neden(d: pd.DataFrame, m: str) -> str:
    """Sapmaya en çok katkı yapan dilim (lig ya da olasılık bandı)."""
    en, ad = 0.0, ""
    for kol in ("lig", "band"):
        for k, g in d.groupby(kol):
            if len(g) < 10:
                continue
            fark = float(g.y.sum() - g[m].sum())
            if abs(fark) > abs(en):
                en, ad = fark, f"{k} ({len(g)} tahmin, beklenen %{g[m].mean() * 100:.0f}, gerçek %{g.y.mean() * 100:.0f})"
    return ad


def _sec_isabet(d: pd.DataFrame, m: str, esik: float | None) -> tuple[int, int, float] | None:
    if esik is None:
        return None
    s = d[d[m] >= esik]
    if s.empty:
        return None
    return len(s), int(s.y.sum()), float(s[m].sum())


def denetle(isabet: pd.DataFrame, onceki: dict | None = None, ayar=None, bugun=None, hafta: int = 8) -> dict:
    """isabet: tarih, lig, pazar, y, Atlas, Nabiz, Kivilcim (Sheet Isabet A/C/D/H/E/F/G).
    onceki: önceki denetim.json (aktif düzeltmeler). ayar: konsey.Ayarlar (uzman/eşik; seçim isabeti için)."""
    d = isabet.copy()
    d["tarih"] = pd.to_datetime(d.tarih, dayfirst=True, errors="coerce")
    d = d.dropna(subset=["tarih", "y"])
    if "lig" in d:
        d["lig"] = d.lig.map(lambda x: lig_esle(str(x)) or str(x))
    bugun = pd.Timestamp(bugun) if bugun is not None else (d.tarih.max() if len(d) else pd.Timestamp.today())
    d = d[(d.tarih > bugun - pd.Timedelta(weeks=hafta)) & (d.tarih <= bugun)]
    eski = dict((onceki or {}).get("duzeltme", {}))
    yeni: dict[str, float] = {}
    bulgular, kayit = [], []
    tarih_s = bugun.strftime("%d.%m.%Y")

    def kaydet(m, pz, lig, n, bek, ger, z, karar, b, not_):
        kayit.append([tarih_s, SIS_AD[m], PZ_AD.get(pz, pz), lig, n, round(bek, 3), round(ger, 3),
                      round(z, 2), karar, round(b, 3), not_])

    for m in MODELLER:
        for pz in PZ_AD:
            g = d[(d.pazar == pz)].dropna(subset=[m])
            if pz == "KG Yok" or g.empty:
                continue
            g = g.assign(band=g[m].map(_band))
            p, y = g[m].to_numpy(float), g.y.to_numpy(float)
            n, z = len(g), _z(p, y)
            anahtar = f"{m}|{pz}|*"
            b_eski = float(eski.get(anahtar, 0.0))
            ad = f"{SIS_AD[m]} · {PZ_AD[pz]}"
            si = _sec_isabet(g, m, ayar.esik.get(pz) if ayar and ayar.uzman.get(pz) == m else None)
            sec_txt = f" Seçimleri: {si[1]}/{si[0]} tuttu (beklenen {si[2]:.1f})." if si else ""
            if n < 20:
                if b_eski:
                    yeni[anahtar] = b_eski
                kaydet(m, pz, "*", n, p.mean(), y.mean(), z, "Veri az", b_eski, "")
                continue
            if abs(z) < Z_ESIK:
                b = b_eski * SONUM if abs(b_eski) > 0.02 else 0.0
                if b:
                    yeni[anahtar] = b
                karar = "Şans"
                not_ = f"sapma %{_sans_ihtimali(z) * 100:.0f} ihtimalle normal"
                if si and si[1] < si[2] - 0.5:
                    bulgular.append(f"{ad}: {si[1]}/{si[0]} tuttu, beklenen {si[2]:.1f}. Şans, %{_sans_ihtimali(z) * 100:.0f} ihtimalle normal; değişiklik yok.")
                kaydet(m, pz, "*", n, p.mean(), y.mean(), z, karar, b, not_)
                continue
            neden = _neden(g, m)
            if n < MIN_N:
                yeni[anahtar] = b_eski
                bulgular.append(f"{ad}: {'fazla iyimser' if z < 0 else 'fazla kötümser'} (beklenen %{p.mean() * 100:.0f}, gerçek %{y.mean() * 100:.0f}, {n} tahmin). En çok: {neden}. {MIN_N} tahmine kadar izleniyor.{sec_txt}")
                kaydet(m, pz, "*", n, p.mean(), y.mean(), z, "İzleniyor", b_eski, neden)
                continue
            test = _gecmiste_dene(g, m)
            if not test or test[2] >= test[1]:
                yeni[anahtar] = b_eski
                bulgular.append(f"{ad}: sapma gerçek ama düzeltme geçmişte işe yaramadı; izleniyor. En çok: {neden}.{sec_txt}")
                kaydet(m, pz, "*", n, p.mean(), y.mean(), z, "İzleniyor", b_eski, f"test: {test and round(test[1], 4)} → {test and round(test[2], 4)}; {neden}")
                continue
            hedef = _fit_b(p, y) + b_eski  # p zaten eski düzeltmeyle üretildi
            b = float(np.clip(b_eski + np.clip(hedef - b_eski, -ADIM, ADIM), -TAVAN, TAVAN))
            yeni[anahtar] = b
            yon = "daha temkinli" if b < b_eski else "daha cesur"
            puan = (kaydir(float(p.mean()), b - b_eski) - p.mean()) * 100
            bulgular.append(f"{ad}: {'fazla iyimser' if z < 0 else 'fazla kötümser'} — beklenen %{p.mean() * 100:.0f}, gerçek %{y.mean() * 100:.0f} ({n} tahmin). En çok: {neden}. Geçmişte test Brier {test[1]:.4f} → {test[2]:.4f}; {SIS_AD[m]} bu pazarda {yon} ({puan:+.1f} puan).{sec_txt}")
            kaydet(m, pz, "*", n, p.mean(), y.mean(), z, "Düzeltildi", b, f"test {test[1]:.4f}→{test[2]:.4f}; {neden}")
            # lig dilimi: sadece belirgin ve yeterli veri varsa
            for lig, gl in g.groupby("lig"):
                if len(gl) < MIN_N_LIG:
                    continue
                pl = _sig(_logit(gl[m].to_numpy(float)) + (b - b_eski))
                zl = _z(pl, gl.y.to_numpy(float))
                kl = f"{m}|{pz}|{lig}"
                bl_eski = float(eski.get(kl, 0.0))
                if abs(zl) >= Z_ESIK:
                    bl = float(np.clip(bl_eski + np.clip(_fit_b(pl, gl.y.to_numpy(float)), -ADIM, ADIM), -TAVAN, TAVAN))
                    yeni[kl] = bl
                    kaydet(m, pz, lig, len(gl), float(pl.mean()), float(gl.y.mean()), zl, "Düzeltildi", bl, "lig dilimi")
                elif bl_eski:
                    yeni[kl] = bl_eski * SONUM
    if not bulgular:
        bulgular.append("Belirgin sapma yok: sistemlerin hataları şans sınırları içinde.")
    return {"tarih": tarih_s, "duzeltme": {k: round(v, 4) for k, v in yeni.items() if abs(v) >= 0.005},
            "bulgular": bulgular, "kayit": kayit}


def kendi_secimler(df: pd.DataFrame) -> list[str]:
    """df: renk (Yesil/Turuncu/Kirmizi/Disi), y. Kullanıcının seçimlerinin renk bazında isabeti."""
    out = []
    for renk, g in df.dropna(subset=["y"]).groupby("renk"):
        out.append(f"{renk}: {int(g.y.sum())}/{len(g)} (%{g.y.mean() * 100:.0f})")
    return out


def uygula(duzeltme: dict, model: str, pazar: str, lig: str, p: float) -> float:
    if not duzeltme:
        return p
    b = float(duzeltme.get(f"{model}|{pazar}|*", 0.0)) + float(duzeltme.get(f"{model}|{pazar}|{lig}", 0.0))
    return kaydir(p, b)


def yukle(yol: Path | None) -> dict:
    if not yol or not Path(yol).exists():
        return {}
    return json.loads(Path(yol).read_text()).get("duzeltme", {})
