"""Avrupa kupaları: iki takım farklı liglerden gelir.

Her sistem takımı kendi liginde ölçer (lig ortalamasına göre hücum ve savunma),
sonra iki lig arasındaki güç farkı ile maç kurulur. Olasılıklar aynı sistemin
kendi dağılımından (Atlas Dixon-Coles, Nabız negatif binom, Kıvılcım Poisson) gelir.
"""
import numpy as np
import pandas as pd

from .dagilim import matristen_pazarlar, poisson_vektor, ust_olasilik_nb, ust_olasilik_poisson
from .isimler import normalize, takim_esle
from .pazarlar import tamamla

KUPALAR = {"sampiyonlar ligi", "avrupa ligi", "konferans ligi", "uefa sampiyonlar ligi",
           "uefa avrupa ligi", "uefa konferans ligi", "champions league", "europa league",
           "conference league"}

# Lig gücü: iki ligin ortalama takımı karşılaşsa gol oranı = güç oranı (Premier League = 1).
# Kulüp Elo lig ortalamalarından (yaklaşık) çevrildi: güç = 10 ** ((elo - 1800) / 700).
LIG_ELO = {
    "Premier League": 1800, "La Liga": 1720, "Serie A": 1710, "Bundesliga": 1700,
    "Ligue 1": 1650, "Portekiz": 1585, "Eredivisie": 1580, "Belcika": 1560,
    "Championship": 1560, "Super Lig": 1545, "2. Bundesliga": 1500,
}
LIG_GUCU = {k: 10 ** ((v - 1800) / 700) for k, v in LIG_ELO.items()}
EV_AVANTAJ_PAYI = 0.8  # kupada ev avantajı lig maçına göre biraz daha az


def kupa_mi(lig_ad: str) -> bool:
    return normalize(lig_ad) in KUPALAR


def takim_bul(ad: str, gecmis: pd.DataFrame, tarih: pd.Timestamp) -> tuple[str, str] | None:
    """Takımı son bir yılda oynadığı ligde bulur: (lig, football-data adı)."""
    son = gecmis[(gecmis.tarih < tarih) & (gecmis.tarih >= tarih - pd.Timedelta(days=365))]
    bulunan = []
    for lig, g in son.groupby("lig"):
        if lig not in LIG_GUCU:
            continue
        t = takim_esle(ad, sorted(set(g.ev) | set(g.dep)))
        if t:
            bulunan.append((lig, t, (g.tarih.max())))
    if not bulunan:
        return None
    lig, t, _ = max(bulunan, key=lambda x: x[2])  # en son oynadığı lig
    return lig, t


def _profil(model, takim: str, rakipler: list[str]):
    """Lig ortalamasına göre (hücum, savunma) ve lig ortalama golü (takım başı)."""
    atti, yedi, hepsi = [], [], []
    for r in rakipler:
        if r == takim:
            continue
        a, b = model.tahmin(takim, r), model.tahmin(r, takim)
        if a and b:
            atti.append((a["_xg"][0] + b["_xg"][1]) / 2)
            yedi.append((a["_xg"][1] + b["_xg"][0]) / 2)
    for i, e in enumerate(rakipler):
        for d in rakipler[i + 1:i + 4]:
            t = model.tahmin(e, d)
            if t:
                hepsi.append(sum(t["_xg"]) / 2)
    if len(atti) < 5 or not hepsi:
        return None
    ort = float(np.mean(hepsi))
    return float(np.mean(atti)) / ort, float(np.mean(yedi)) / ort, ort


def _ev_carpani(lig_gecmisi: pd.DataFrame, tarih: pd.Timestamp) -> float:
    g = lig_gecmisi[(lig_gecmisi.tarih < tarih) & (lig_gecmisi.tarih >= tarih - pd.Timedelta(days=400))]
    h = float(np.sqrt(g.evg.mean() / max(g.depg.mean(), 1e-6))) if len(g) else 1.1
    return 1 + (h - 1) * EV_AVANTAJ_PAYI


def _dagit(ad: str, model, lam: float, mu: float) -> dict:
    if ad == "Atlas":
        rho = model.rho
        m = np.outer(poisson_vektor(lam), poisson_vektor(mu))
        m[0, 0] *= 1 - lam * mu * rho
        m[0, 1] *= 1 + lam * rho
        m[1, 0] *= 1 + mu * rho
        m[1, 1] *= 1 - rho
        m /= m.sum()
        out = matristen_pazarlar(m)
        iy = (lam + mu) * model.iy_pay
        out["IY 1.5 Ust"] = ust_olasilik_poisson(iy, 1.5)
        out["IY 2.5 Ust"] = ust_olasilik_poisson(iy, 2.5)
        return out
    kg = float((1 - np.exp(-lam)) * (1 - np.exp(-mu)))
    if ad == "Nabiz":
        ort, iy = lam + mu, (lam + mu) * model.lig_iy_pay
        out = {f"MS {k}.5 Ust": ust_olasilik_nb(ort, model.r, k + 0.5) for k in (2, 3, 4, 5, 6)}
        out["IY 1.5 Ust"] = ust_olasilik_nb(iy, model.r, 1.5)
        out["IY 2.5 Ust"] = ust_olasilik_nb(iy, model.r, 2.5)
    else:
        iy = (lam + mu) * model.iy_pay
        out = {f"MS {k}.5 Ust": ust_olasilik_poisson(lam + mu, k + 0.5) for k in (2, 3, 4, 5, 6)}
        out["IY 1.5 Ust"] = ust_olasilik_poisson(iy, 1.5)
        out["IY 2.5 Ust"] = ust_olasilik_poisson(iy, 2.5)
    out["KG Var"] = kg
    return out


def kupa_tahmin(motor_ev, motor_dep, ev: str, dep: str, lig_ev: str, lig_dep: str,
                gecmis_ev: pd.DataFrame, gecmis_dep: pd.DataFrame, tarih: pd.Timestamp):
    """motor_ev/motor_dep: takımların kendi liglerinde eğitilmiş Motor'lar.
    Döner: ({model: olasılıklar veya None}, (λ_ev, λ_dep) Atlas'tan veya None)."""
    takim_ev = sorted(set(gecmis_ev.ev) | set(gecmis_ev.dep))
    takim_dep = sorted(set(gecmis_dep.ev) | set(gecmis_dep.dep))
    son_ev = gecmis_ev[gecmis_ev.tarih >= tarih - pd.Timedelta(days=365)]
    son_dep = gecmis_dep[gecmis_dep.tarih >= tarih - pd.Timedelta(days=365)]
    takim_ev = sorted(set(son_ev.ev) | set(son_ev.dep)) or takim_ev
    takim_dep = sorted(set(son_dep.ev) | set(son_dep.dep)) or takim_dep
    guc = np.sqrt(LIG_GUCU[lig_ev] / LIG_GUCU[lig_dep])
    h = _ev_carpani(gecmis_ev, tarih)
    out, xg = {}, None
    for ad in motor_ev.modeller:
        me, md = motor_ev.modeller[ad], motor_dep.modeller[ad]
        pe = _profil(me, ev, takim_ev) if getattr(me, "hazir", False) else None
        pd_ = _profil(md, dep, takim_dep) if getattr(md, "hazir", False) else None
        if not pe or not pd_:
            out[ad] = None
            continue
        ort = np.sqrt(pe[2] * pd_[2])  # iki lig ortalamasının geometrik ortalaması
        lam = ort * pe[0] * pd_[1] * guc * h
        mu = ort * pd_[0] * pe[1] / guc / h
        out[ad] = tamamla(_dagit(ad, me, lam, mu))
        if ad == "Atlas":
            xg = (float(lam), float(mu))
    return out, xg
