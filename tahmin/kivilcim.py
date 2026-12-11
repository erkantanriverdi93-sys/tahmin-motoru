"""Kıvılcım: ham gol ortalamaları (ev sahibi iç saha, deplasman dış saha)."""
import numpy as np
import pandas as pd

from .dagilim import ust_olasilik_poisson

MIN_MAC = 4


class Kivilcim:
    ad = "Kivilcim"

    def __init__(self, gun: int = 300):
        self.gun = gun

    def fit(self, gecmis: pd.DataFrame, tarih: pd.Timestamp) -> "Kivilcim":
        g = gecmis[(gecmis.tarih < tarih) & (gecmis.tarih >= tarih - pd.Timedelta(days=self.gun))]
        self.hazir = len(g) >= 30
        if not self.hazir:
            return self
        self.ic = g.groupby("ev").agg(atti=("evg", "mean"), yedi=("depg", "mean"), n=("evg", "size"))
        self.dis = g.groupby("dep").agg(atti=("depg", "mean"), yedi=("evg", "mean"), n=("depg", "size"))
        gi = g.dropna(subset=["eviy"])
        self.iy_pay = float((gi.eviy + gi.depiy).sum() / max((gi.evg + gi.depg).sum(), 1))
        return self

    def tahmin(self, ev: str, dep: str, carpan: float = 1.0) -> dict | None:
        if not self.hazir or ev not in self.ic.index or dep not in self.dis.index:
            return None
        e, d = self.ic.loc[ev], self.dis.loc[dep]
        if e.n < MIN_MAC or d.n < MIN_MAC:
            return None
        lam = (e.atti + d.yedi) / 2
        mu = (d.atti + e.yedi) / 2
        lam, mu = lam * carpan, mu * carpan
        out = {f"MS {k}.5 Ust": ust_olasilik_poisson(lam + mu, k + 0.5) for k in (2, 3, 4, 5, 6)}
        out["KG Var"] = float((1 - np.exp(-lam)) * (1 - np.exp(-mu)))
        iy = (lam + mu) * self.iy_pay
        out["IY 1.5 Ust"] = ust_olasilik_poisson(iy, 1.5)
        out["IY 2.5 Ust"] = ust_olasilik_poisson(iy, 2.5)
        out["_xg"] = (float(lam), float(mu))
        return out
