"""Nabız: son 8 maç formu, negatif binom toplam gol, takımın ilk yarı payı."""
import numpy as np
import pandas as pd

from .dagilim import ust_olasilik_nb

SON_N = 8
MIN_MAC = 5
IY_DAGILIM = "nb"  # "nb" ya da "poisson": İY toplamının dağılımı
IY_ONCUL = float("inf")  # 16.12.2026: takım İY payı gürültülü (test: İY1.5 eşikte %41,9→%47,2), lig payı kullanılır;
# İY payını lig ortalamasına çeken öncül ağırlık (gol)


class Nabiz:
    ad = "Nabiz"

    def __init__(self, son_n: int = SON_N, xg: float = 0.7):
        self.son_n = son_n
        self.xg = xg

    def fit(self, gecmis: pd.DataFrame, tarih: pd.Timestamp) -> "Nabiz":
        g = gecmis[(gecmis.tarih < tarih) & (gecmis.tarih >= tarih - pd.Timedelta(days=400))]
        self.hazir = len(g) >= 30
        if not self.hazir:
            return self
        def k(gol, xg):
            if not self.xg or xg.name not in g:
                return gol
            return gol.where(xg.isna(), (1 - self.xg) * gol + self.xg * xg)

        exg = g.evxg if "evxg" in g else pd.Series(np.nan, index=g.index, name="evxg")
        dxg = g.depxg if "depxg" in g else pd.Series(np.nan, index=g.index, name="depxg")
        ev = pd.DataFrame({"takim": g.ev, "tarih": g.tarih, "atti": k(g.evg, exg), "yedi": k(g.depg, dxg),
                           "iy": g.eviy + g.depiy, "top": g.evg + g.depg})
        dp = pd.DataFrame({"takim": g.dep, "tarih": g.tarih, "atti": k(g.depg, dxg), "yedi": k(g.evg, exg),
                           "iy": g.eviy + g.depiy, "top": g.evg + g.depg})
        uzun = pd.concat([ev, dp]).sort_values("tarih")
        son = uzun.groupby("takim").tail(self.son_n)
        self.form = son.groupby("takim").agg(atti=("atti", "mean"), yedi=("yedi", "mean"),
                                             iy=("iy", "sum"), top=("top", "sum"),
                                             n=("atti", "size"))
        tot = g.evg + g.depg
        self.lig_ort = float(tot.mean())
        self.ev_carpan = float(np.sqrt(g.evg.mean() / max(g.depg.mean(), 1e-6)))
        var = float(tot.var())
        self.r = self.lig_ort ** 2 / (var - self.lig_ort) if var > self.lig_ort else None
        gi = g.dropna(subset=["eviy"])
        self.lig_iy_pay = float((gi.eviy + gi.depiy).sum() / max((gi.evg + gi.depg).sum(), 1))
        return self

    def tahmin(self, ev: str, dep: str, carpan: float = 1.0) -> dict | None:
        if not self.hazir or ev not in self.form.index or dep not in self.form.index:
            return None
        fe, fd = self.form.loc[ev], self.form.loc[dep]
        if fe.n < min(MIN_MAC, self.son_n) or fd.n < min(MIN_MAC, self.son_n):
            return None
        lam = (fe.atti + fd.yedi) / 2 * self.ev_carpan
        mu = (fd.atti + fe.yedi) / 2 / self.ev_carpan
        lam, mu = lam * carpan, mu * carpan
        ort = lam + mu
        out = {f"MS {k}.5 Ust": ust_olasilik_nb(ort, self.r, k + 0.5) for k in (2, 3, 4, 5, 6)}
        out["KG Var"] = float((1 - np.exp(-lam)) * (1 - np.exp(-mu)))

        def pay(f):
            if IY_ONCUL == float("inf"):
                return self.lig_iy_pay
            return (f.iy + IY_ONCUL * self.lig_iy_pay) / (f.top + IY_ONCUL)

        iy_ort = ort * (pay(fe) + pay(fd)) / 2
        # NB'nin binom inceltmesi yine NB'dir (aynı r)
        if IY_DAGILIM == "poisson":
            out["IY 1.5 Ust"] = float(1 - np.exp(-iy_ort) * (1 + iy_ort))
            out["IY 2.5 Ust"] = float(1 - np.exp(-iy_ort) * (1 + iy_ort + iy_ort ** 2 / 2))
        else:
            out["IY 1.5 Ust"] = ust_olasilik_nb(iy_ort, self.r, 1.5)
            out["IY 2.5 Ust"] = ust_olasilik_nb(iy_ort, self.r, 2.5)
        out["_xg"] = (float(lam), float(mu))
        return out
