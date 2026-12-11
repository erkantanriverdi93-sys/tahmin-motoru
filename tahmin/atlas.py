"""Atlas: Poisson + Dixon-Coles, ligdeki tüm maçlardan atak/savunma gücü.

Zaman ağırlıklı (yarı ömür ~1 yıl). Önce ağırlıklı Poisson regresyonu
(analitik gradyan), sonra düşük skor düzeltmesi rho tek boyutlu bulunur.
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar

from .dagilim import MAX_GOL, matristen_pazarlar, poisson_vektor, ust_olasilik_poisson

XI = 0.0019          # günlük zaman sönümü
MIN_MAC = 6          # takım başına en az maç


def _tau(x, y, lam, mu, rho):
    t = np.ones_like(lam)
    t = np.where((x == 0) & (y == 0), 1 - lam * mu * rho, t)
    t = np.where((x == 0) & (y == 1), 1 + lam * rho, t)
    t = np.where((x == 1) & (y == 0), 1 + mu * rho, t)
    t = np.where((x == 1) & (y == 1), 1 - rho, t)
    return t


class Atlas:
    ad = "Atlas"

    def __init__(self, xi: float = XI, xg: float = 0.7):
        """xg: hedefte gol yerine xG payı (0 = sadece gol). xG yoksa gol kullanılır."""
        self.xi = xi
        self.xg = xg

    def fit(self, gecmis: pd.DataFrame, tarih: pd.Timestamp) -> "Atlas":
        g = gecmis[(gecmis.tarih < tarih) & (gecmis.tarih >= tarih - pd.Timedelta(days=730))]
        sayi = pd.concat([g.ev, g.dep]).value_counts()
        self.takimlar = sorted(sayi.index)
        self.yeterli = set(sayi[sayi >= MIN_MAC].index)
        idx = {t: i for i, t in enumerate(self.takimlar)}
        n = len(self.takimlar)
        self.hazir = n >= 4 and len(g) >= 30
        if not self.hazir:
            return self
        h = g.ev.map(idx).to_numpy()
        a = g.dep.map(idx).to_numpy()
        x0 = g.evg.to_numpy(float)
        y0 = g.depg.to_numpy(float)
        if self.xg and "evxg" in g:
            ex = g.evxg.to_numpy(float)
            dx = g.depxg.to_numpy(float)
            x = np.where(np.isnan(ex), x0, (1 - self.xg) * x0 + self.xg * np.nan_to_num(ex))
            y = np.where(np.isnan(dx), y0, (1 - self.xg) * y0 + self.xg * np.nan_to_num(dx))
        else:
            x, y = x0, y0
        w = np.exp(-self.xi * (tarih - g.tarih).dt.days.to_numpy(float))

        def nll(p):
            att, dfn, home = p[:n], p[n:2 * n], p[2 * n]
            att = att - att.mean()
            ll = home + att[h] + dfn[a]
            lm = att[a] + dfn[h]
            lam, mu = np.exp(ll), np.exp(lm)
            f = np.sum(w * (lam - x * ll + mu - y * lm))
            r1, r2 = w * (lam - x), w * (mu - y)
            g_att = np.bincount(h, r1, n) + np.bincount(a, r2, n)
            g_att = g_att - g_att.mean()
            g_def = np.bincount(a, r1, n) + np.bincount(h, r2, n)
            reg = 1e-3  # küçük ridge: az maçlı takımlar uçmasın
            f += reg * (np.sum(att ** 2) + np.sum(dfn ** 2))
            g_att += 2 * reg * att
            g_def += 2 * reg * dfn
            return f, np.concatenate([g_att, g_def, [r1.sum()]])

        res = minimize(nll, np.zeros(2 * n + 1), jac=True, method="L-BFGS-B")
        p = res.x
        self.att = dict(zip(self.takimlar, p[:n] - p[:n].mean()))
        self.dfn = dict(zip(self.takimlar, p[n:2 * n]))
        self.home = p[2 * n]
        lam = np.exp(self.home + (p[:n] - p[:n].mean())[h] + p[n:2 * n][a])
        mu = np.exp((p[:n] - p[:n].mean())[a] + p[n:2 * n][h])

        def rho_nll(rho):
            t = _tau(x0, y0, lam, mu, rho)
            return -np.sum(w * np.log(np.clip(t, 1e-9, None)))

        self.rho = minimize_scalar(rho_nll, bounds=(-0.2, 0.2), method="bounded").x
        iy = g.dropna(subset=["eviy"])
        tot = (iy.evg + iy.depg).sum()
        self.iy_pay = float((iy.eviy + iy.depiy).sum() / tot) if tot else 0.44
        return self

    def lambdalar(self, ev: str, dep: str):
        if not self.hazir or ev not in self.yeterli or dep not in self.yeterli:
            return None
        lam = np.exp(self.home + self.att[ev] + self.dfn[dep])
        mu = np.exp(self.att[dep] + self.dfn[ev])
        return float(lam), float(mu)

    def tahmin(self, ev: str, dep: str, carpan: float = 1.0) -> dict | None:
        l = self.lambdalar(ev, dep)
        if l is None:
            return None
        lam, mu = l[0] * carpan, l[1] * carpan
        m = np.outer(poisson_vektor(lam), poisson_vektor(mu))
        m[0, 0] *= 1 - lam * mu * self.rho
        m[0, 1] *= 1 + lam * self.rho
        m[1, 0] *= 1 + mu * self.rho
        m[1, 1] *= 1 - self.rho
        m /= m.sum()
        out = matristen_pazarlar(m)
        iy = (lam + mu) * self.iy_pay
        out["IY 1.5 Ust"] = ust_olasilik_poisson(iy, 1.5)
        out["IY 2.5 Ust"] = ust_olasilik_poisson(iy, 2.5)
        out["_xg"] = (lam, mu)
        return out
