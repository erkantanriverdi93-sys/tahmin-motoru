"""Kendini yenileme: her sistem kendi geçmiş tahminlerini sonuçlarla karşılaştırır,
nerede yanıldığını bulur ve olasılıklarını buna göre düzeltir.

1) Hata raporu: sistem × pazar × lig için ortalama tahmin, gerçekleşen oran, sapma ve Brier.
2) Düzeltme: sistem × pazar için lojistik yeniden kalibrasyon
       p' = σ(a + b·logit(p))
   (b < 1 ise sistem fazla emin demektir). Lig için ek bir kayma öğrenilir ama az
   maç varsa sıfıra çekilir (büzülme). Yeterli veri yoksa düzeltme yapılmaz.
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from .pazarlar import MODELLER

MIN_ORNEK = 200        # sistem × pazar düzeltmesi için en az sonuç
LIG_BUZULME = 150      # lig kaymasının ağırlığı = n / (n + LIG_BUZULME)
EPS = 1e-4


def _logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p))


def _sigmoid(x):
    return 1 / (1 + np.exp(-x))


def _fit_ab(z, y, w=None, ridge=2.0):
    """Lojistik a, b; (a, b) -> (0, 1) yönüne ridge ile çekilir."""
    w = np.ones_like(y) if w is None else w

    def f(t):
        a, b = t
        q = _sigmoid(a + b * z)
        ll = -np.sum(w * (y * np.log(np.clip(q, EPS, 1)) + (1 - y) * np.log(np.clip(1 - q, EPS, 1))))
        return ll + ridge * (a ** 2 + (b - 1) ** 2)

    return minimize(f, [0.0, 1.0], method="L-BFGS-B", bounds=[(-2, 2), (0.3, 1.5)]).x


@dataclass
class Duzeltici:
    """sistem × pazar katsayıları ve lig kaymaları."""
    ab: dict = field(default_factory=dict)        # (model, pazar) -> (a, b)
    lig: dict = field(default_factory=dict)       # (model, pazar, lig) -> kayma (logit)

    def fit(self, sonuclar: pd.DataFrame) -> "Duzeltici":
        """sonuclar: pazar, lig, y, Atlas, Nabiz, Kivilcim kolonları."""
        d0 = sonuclar.dropna(subset=["y"])
        for pazar, d in d0.groupby("pazar"):
            for m in MODELLER:
                g = d.dropna(subset=[m])
                if len(g) < MIN_ORNEK:
                    continue
                z, y = _logit(g[m].to_numpy(float)), g.y.to_numpy(float)
                a, b = _fit_ab(z, y)
                self.ab[(m, pazar)] = (float(a), float(b))
                artik = y - _sigmoid(a + b * z)
                for lig, idx in g.groupby("lig").indices.items():
                    n = len(idx)
                    q = _sigmoid(a + b * z[idx])
                    # artığı logit ölçeğine çevir (yaklaşık), az maçta sıfıra büzül
                    kay = artik[idx].mean() / max(np.mean(q * (1 - q)), 0.05)
                    self.lig[(m, pazar, lig)] = float(np.clip(kay * n / (n + LIG_BUZULME), -0.5, 0.5))
        return self

    def uygula(self, model: str, pazar: str, lig: str, p: float) -> float:
        if p is None or np.isnan(p):
            return p
        a, b = self.ab.get((model, pazar), (0.0, 1.0))
        k = self.lig.get((model, pazar, lig), 0.0)
        return float(_sigmoid(a + b * _logit(p) + k))

    def tablo_uygula(self, t: pd.DataFrame) -> pd.DataFrame:
        """Backtest tablosundaki üç sistem kolonunu düzeltir (KG Yok = 1 − KG Var korunur)."""
        out = t.copy()
        for m in MODELLER:
            out[m] = [self.uygula(m, pz if pz != "KG Yok" else "KG Var", lg, p if pz != "KG Yok" else 1 - p)
                      if pd.notna(p) else np.nan for m_, pz, lg, p in zip([m] * len(t), t.pazar, t.lig, t[m])]
            kgy = out.pazar == "KG Yok"
            out.loc[kgy, m] = 1 - out.loc[kgy, m]
        return out

    def ozet(self) -> list[dict]:
        return [{"model": m, "pazar": p, "a": round(a, 3), "b": round(b, 3)} for (m, p), (a, b) in self.ab.items()]


def hata_raporu(sonuclar: pd.DataFrame, min_n: int = 50) -> pd.DataFrame:
    """Sistem × pazar × lig: ortalama tahmin, gerçekleşen, sapma (puan), Brier ve fazla emin olma.
    'fazla_emin' > 0: yüksek olasılıklı tahminler beklenenden az tutuyor."""
    rows = []
    d0 = sonuclar.dropna(subset=["y"])
    d0 = d0[d0.pazar != "KG Yok"]
    for (pazar, lig), d in list(d0.groupby(["pazar", "lig"])) + [((p, "Hepsi"), g) for p, g in d0.groupby("pazar")]:
        for m in MODELLER:
            g = d.dropna(subset=[m])
            if len(g) < min_n:
                continue
            p, y = g[m].to_numpy(float), g.y.to_numpy(float)
            ust = p >= np.quantile(p, 0.8)
            rows.append({"sistem": m, "pazar": pazar, "lig": lig, "n": len(g),
                         "tahmin": p.mean(), "gercek": y.mean(), "sapma_puan": 100 * (p.mean() - y.mean()),
                         "brier": float(np.mean((p - y) ** 2)),
                         "fazla_emin_puan": 100 * (p[ust].mean() - y[ust].mean())})
    return pd.DataFrame(rows)


def hata_ozeti(rapor: pd.DataFrame, n: int = 8) -> list[str]:
    """En büyük hatalar, Türkçe kısa satırlar."""
    r = rapor[rapor.lig != "Hepsi"].copy()
    r["skor"] = r.sapma_puan.abs() * np.sqrt(r.n)
    out = []
    for x in r.sort_values("skor", ascending=False).head(n).itertuples():
        yon = "fazla" if x.sapma_puan > 0 else "az"
        out.append(f"{x.sistem} · {x.lig} · {x.pazar}: {abs(x.sapma_puan):.1f} puan {yon} tahmin ({x.n} maç)")
    h = rapor[rapor.lig == "Hepsi"]
    for x in h[h.fazla_emin_puan > 3].sort_values("fazla_emin_puan", ascending=False).head(4).itertuples():
        out.append(f"{x.sistem} · {x.pazar}: en emin olduğu maçlarda {x.fazla_emin_puan:.1f} puan fazla emin")
    return out


def ogren(gecmis: pd.DataFrame, tarih: pd.Timestamp, ayar_hafta: int = 26, duzeltme_hafta: int = 52) -> dict:
    """Kendini yenileme turu (tarih'ten önceki veriyle):
    1) her lig için sistem ayarlarını seç, 2) son duzeltme_hafta haftayı bu ayarlarla ileriye dönük
    tahmin et, 3) hatalardan düzeltici öğren, 4) hata raporu çıkar."""
    from .ayar_arama import lig_ayari
    from .backtest import tahminler

    tarih = pd.Timestamp(tarih)
    ayarlar = {lig: lig_ayari(ld, tarih, ayar_hafta) for lig, ld in gecmis.groupby("lig")}
    t = tahminler(gecmis, tarih - pd.Timedelta(weeks=duzeltme_hafta), ayarlar, bitis=tarih)
    duz = Duzeltici().fit(t)
    from .ust_model import UstModel
    ust = UstModel().fit(duz.tablo_uygula(t))
    rapor = hata_raporu(t)
    return {"tarih": tarih, "ayarlar": ayarlar, "duzeltici": duz, "ust": ust, "rapor": rapor,
            "ozet": hata_ozeti(rapor), "tahminler": t}


def kaydet(o: dict, yol) -> None:
    import json
    from pathlib import Path
    veri = {"tarih": str(o["tarih"].date()), "ayarlar": o["ayarlar"],
            "ab": [[m, p, a, b] for (m, p), (a, b) in o["duzeltici"].ab.items()],
            "lig": [[m, p, l, k] for (m, p, l), k in o["duzeltici"].lig.items()], "ozet": o["ozet"],
            "ust": o["ust"].w if o.get("ust") else {}}
    Path(yol).write_text(json.dumps(veri, ensure_ascii=False, indent=1))


def yukle(yol) -> dict:
    import json
    from pathlib import Path
    v = json.loads(Path(yol).read_text())
    d = Duzeltici({(m, p): (a, b) for m, p, a, b in v["ab"]}, {(m, p, l): k for m, p, l, k in v["lig"]})
    from .ust_model import UstModel
    return {"ayarlar": v["ayarlar"], "duzeltici": d, "ozet": v.get("ozet", []), "ust": UstModel(v.get("ust") or {})}
