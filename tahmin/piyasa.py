"""Piyasa görüşü: bahisçinin MS 2.5 Üst/Alt oranından beklenen toplam golü çıkarır ve
sistemlerin beklenen golünü buna doğru çeker. Böylece piyasanın bilgisi bütün pazarlara yayılır.

λ_piyasa: Poisson'da P(toplam ≥ 3) = piyasa olasılığı olan toplam gol.
Yeni toplam = (1 − w)·λ_sistem + w·λ_piyasa; ev/dep oranı sistemde kalır.
"""
import numpy as np
from scipy.optimize import brentq
from scipy.stats import poisson

AGIRLIK = 0.7  # backtest: 0.7 tüm pazarlarda iyileştirdi, sistemlerin kendi görüşü de kalıyor


def piyasa_olasiligi(ust: float, alt: float) -> float | None:
    """Marjı çıkarılmış MS 2.5 Üst olasılığı."""
    if not (ust and alt and ust > 1 and alt > 1) or np.isnan(ust) or np.isnan(alt):
        return None
    return (1 / ust) / ((1 / ust) + (1 / alt))


def piyasa_lambda(p_ust25: float) -> float:
    return brentq(lambda l: poisson.sf(2, l) - p_ust25, 0.05, 12.0)


def carpan(sistem_toplam: float, p_ust25: float | None, w: float = AGIRLIK) -> float:
    if p_ust25 is None or not sistem_toplam or sistem_toplam <= 0:
        return 1.0
    lm = piyasa_lambda(min(max(p_ust25, 0.02), 0.98))
    return ((1 - w) * sistem_toplam + w * lm) / sistem_toplam
