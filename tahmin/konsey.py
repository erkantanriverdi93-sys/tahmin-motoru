"""Konsey: uzman eşiği, renk, önerilen tutar ve EV kontrolü."""
from dataclasses import dataclass, field

from .pazarlar import BASLANGIC_ESIK, BASLANGIC_UZMAN, MODELLER, PAZARLAR

EV_ESIK = 0.05
TUTAR_PAYI = {"yesil": 1.0, "turuncu": 0.5, "kirmizi": 0.25}


@dataclass
class Ayarlar:
    uzman: dict = field(default_factory=lambda: dict(BASLANGIC_UZMAN))
    esik: dict = field(default_factory=lambda: dict(BASLANGIC_ESIK))


@dataclass
class Oneri:
    pazar: str
    uzman: str
    olasilik: float      # uzmanın olasılığı
    esik: float
    oy: int              # eşiği geçen sistem sayısı (uzman dahil)
    renk: str
    tutar_payi: float
    oran: float | None = None
    ev_deger: float | None = None
    en_az_oran: float = 0.0
    deger_yok: bool = False  # oran girildi ve EV < %5 -> satır kırmızı

    @property
    def fark(self) -> float:
        return self.olasilik - self.esik


def renk(oy: int) -> str:
    return {3: "yesil", 2: "turuncu"}.get(oy, "kirmizi")


def en_az_oran(p: float) -> float:
    """EV >= %5 için gereken en düşük oran."""
    return round((1 + EV_ESIK) / p, 2) if p > 0 else float("inf")


def degerlendir(olas: dict, ayar: Ayarlar, oranlar: dict | None = None) -> list[Oneri]:
    """olas: {model: {pazar: p}} (model None olabilir). Sadece uzman eşiği geçince öneri."""
    out = []
    for pazar in PAZARLAR:
        uz = ayar.uzman[pazar]
        esik = ayar.esik[pazar]
        pu = (olas.get(uz) or {}).get(pazar)
        if pu is None or pu < esik:
            continue
        oy = sum(1 for m in MODELLER if (olas.get(m) or {}).get(pazar, -1) >= esik)
        r = renk(oy)
        o = Oneri(pazar, uz, pu, esik, oy, r, TUTAR_PAYI[r], en_az_oran=en_az_oran(pu))
        oran = (oranlar or {}).get(pazar)
        if oran:
            o.oran = oran
            o.ev_deger = pu * oran - 1
            o.deger_yok = o.ev_deger < EV_ESIK
        out.append(o)
    return out


def tutar(oneri: Oneri, birim: float, bakiye: float) -> float:
    """Limit yok, sadece bakiye kontrolü."""
    return round(min(birim * oneri.tutar_payi, max(bakiye, 0.0)), 2)


def en_iyi(oneriler: list[tuple], n: int = 5, model: str | None = None) -> list[tuple]:
    """(mac, Oneri) listesinden eşiğe göre en güçlü n tanesi. model verilirse sadece onun uzmanlıkları."""
    secim = [x for x in oneriler if model is None or x[1].uzman == model]
    return sorted(secim, key=lambda x: (x[1].oy, x[1].fark / max(x[1].esik, 1e-6)), reverse=True)[:n]
