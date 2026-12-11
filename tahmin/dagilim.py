"""Olasılık yardımcıları: Poisson, negatif binom, skor matrisinden pazarlar."""
import numpy as np
from scipy.stats import nbinom, poisson

MAX_GOL = 12


def poisson_vektor(lam: float, n: int = MAX_GOL) -> np.ndarray:
    return poisson.pmf(np.arange(n + 1), max(lam, 1e-9))


def ust_olasilik_poisson(lam: float, cizgi: float) -> float:
    return float(poisson.sf(int(cizgi), max(lam, 1e-9)))


def ust_olasilik_nb(ort: float, r: float | None, cizgi: float) -> float:
    """Toplam gol ~ NB(ort, r). r None/çok büyükse Poisson."""
    if r is None or not np.isfinite(r) or r > 1e4:
        return ust_olasilik_poisson(ort, cizgi)
    p = r / (r + ort)
    return float(nbinom.sf(int(cizgi), r, p))


def matristen_pazarlar(m: np.ndarray) -> dict:
    """Skor matrisi m[ev, dep] -> MS üst ve KG Var olasılıkları."""
    n = m.shape[0]
    toplam = np.add.outer(np.arange(n), np.arange(n))
    out = {"KG Var": float(m[1:, 1:].sum())}
    for k in (2, 3, 4, 5, 6):
        out[f"MS {k}.5 Ust"] = float(m[toplam > k].sum())
    return out
