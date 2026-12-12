"""Üst model (Uzman): üç sistemin olasılıklarını pazar başına birleştirir.

p = σ(b0 + bA·logit(Atlas) + bN·logit(Nabız) + bK·logit(Kıvılcım))
Ağırlıklar son 52 haftanın ileriye dönük (düzeltilmiş) tahminlerinden öğrenilir;
ridge eşit ağırlığa (1/3) doğru çeker. Sadece testte mevcut uzmandan iyi çıkan
pazarlarda kullanılır (12.2026 testi, 4.813 maç: İY 2.5 +3,5, MS 2.5 +1,3, MS 4.5 +1,3 puan).
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .pazarlar import MODELLER

UST_PAZARLAR = ["IY 2.5 Ust", "MS 2.5 Ust", "MS 4.5 Ust"]
MIN_ORNEK = 300
RIDGE = 1.0
EPS = 1e-4


def _logit(p):
    p = np.clip(np.asarray(p, float), EPS, 1 - EPS)
    return np.log(p / (1 - p))


def _fit(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    k = X.shape[1]
    X = np.c_[np.ones(len(X)), X]
    hedef = np.r_[0.0, np.full(k, 1 / k)]
    w = hedef.copy()
    R = RIDGE * np.eye(k + 1)
    R[0, 0] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (p - y) + R @ (w - hedef)
        H = (X.T * (p * (1 - p))) @ X + R + 1e-9 * np.eye(k + 1)
        adim = np.linalg.solve(H, g)
        w -= adim
        if np.abs(adim).max() < 1e-8:
            break
    return w


@dataclass
class UstModel:
    w: dict = field(default_factory=dict)   # pazar -> [b0, bAtlas, bNabiz, bKivilcim]

    def fit(self, t: pd.DataFrame) -> "UstModel":
        """t: pazar, y, Atlas, Nabiz, Kivilcim."""
        for pazar in UST_PAZARLAR:
            g = t[t.pazar == pazar].dropna(subset=MODELLER + ["y"])
            if len(g) < MIN_ORNEK:
                continue
            self.w[pazar] = [float(x) for x in _fit(_logit(g[MODELLER].to_numpy()), g.y.to_numpy(float))]
        return self

    def tahmin(self, olas: dict) -> dict:
        """olas: {model: {pazar: p} | None} -> {pazar: p} (üç sistem de varsa)."""
        out = {}
        for pazar, w in self.w.items():
            ps = [(olas.get(m) or {}).get(pazar) for m in MODELLER]
            if any(p is None or np.isnan(p) for p in ps):
                continue
            z = w[0] + float(np.dot(w[1:], _logit(ps)))
            out[pazar] = float(1 / (1 + np.exp(-z)))
        return out
