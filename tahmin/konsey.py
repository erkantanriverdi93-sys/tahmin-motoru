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


def degerlendir(olas: dict, ayar: Ayarlar, oranlar: dict | None = None, ust: dict | None = None) -> list[Oneri]:
    """olas: {model: {pazar: p}} (model None olabilir). Sadece uzman eşiği geçince öneri.
    ust: üst model olasılıkları {pazar: p}; verilen pazarlarda uzmanın yerine kapıyı o tutar."""
    out = []
    for pazar in PAZARLAR:
        uz = ayar.uzman[pazar]
        esik = ayar.esik[pazar]
        pu = (ust or {}).get(pazar, (olas.get(uz) or {}).get(pazar))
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


# --- Günlük dağıtım: maç başına en fazla 2 öneri ---------------------------

MAKS_ONERI = 2


def aile(pazar: str) -> str:
    return "KG" if pazar.startswith("KG") else "IY" if pazar.startswith("IY") else "MS"


def gunluk_dagit(gun: dict[str, list[Oneri]]) -> dict[str, list[Oneri]]:
    """gun: {mac: öneriler} (aynı gün). Her maça en fazla 2 öneri, her aileden (KG/İY/MS) bir tane;
    önce oy sayısı, sonra o gün o pazardaki sırası. Hiç önerisi kalmayan pazar için boş yeri olan
    en uygun 2 maça eklenir; boş yer yoksa aynı aileden başka maçlarda da önerilen bir pazar onunla değişir."""
    sira = {}
    for p in {o.pazar for l in gun.values() for o in l}:
        vals = sorted(o.olasilik for l in gun.values() for o in l if o.pazar == p)
        for mac, l in gun.items():
            for o in l:
                if o.pazar == p:
                    sira[(mac, p)] = sum(v <= o.olasilik for v in vals) / len(vals)
    anahtar = lambda mac, o: (o.oy, sira[(mac, o.pazar)])

    secim = {}
    for mac, l in gun.items():
        en = {}
        for o in l:
            a = aile(o.pazar)
            if a not in en or anahtar(mac, o) > anahtar(mac, en[a]):
                en[a] = o
        secim[mac] = sorted(en.values(), key=lambda o: anahtar(mac, o), reverse=True)[:MAKS_ONERI]

    def sayi(p):
        return sum(any(o.pazar == p for o in s) for s in secim.values())

    for p in sorted({o.pazar for l in gun.values() for o in l}):
        if sayi(p):
            continue
        adaylar = []
        for mac, l in gun.items():
            o = next((x for x in l if x.pazar == p), None)
            if o and len(secim[mac]) < MAKS_ONERI and all(aile(x.pazar) != aile(p) for x in secim[mac]):
                adaylar.append((anahtar(mac, o), mac, o))
        adaylar.sort(key=lambda x: x[0], reverse=True)
        for _, mac, o in adaylar[:2]:
            secim[mac].append(o)
        if adaylar:
            continue
        degis = []
        for mac, l in gun.items():
            o = next((x for x in l if x.pazar == p), None)
            eski = next((x for x in secim[mac] if aile(x.pazar) == aile(p)), None) if o else None
            if o and eski:
                degis.append((anahtar(mac, o), mac, o, eski))
        degis.sort(key=lambda x: x[0], reverse=True)
        yapilan = 0
        for _, mac, o, eski in degis:
            if yapilan >= 2:
                break
            if sayi(eski.pazar) <= 1:
                continue
            secim[mac][secim[mac].index(eski)] = o
            yapilan += 1
    return secim


# --- Zayıf lig: önerisi gizlenir ----------------------------------------------

LIG_MIN_MAC, LIG_MIN_ISABET = 50, 0.50
LIG_MIN_ORANLI, LIG_MIN_GETIRI = 30, -0.05


def zayif_ligler(sonuclar) -> set[str]:
    """sonuclar: lig, y (1/0), oran (boş olabilir), secildi (en az bir sistem eşiği geçti) kolonlu tablo.
    En az 50 seçimde isabet %50'nin altındaysa ya da en az 30 oranlı seçimde getiri −%5'ten kötüyse lig zayıftır."""
    import numpy as np
    out = set()
    d = sonuclar[sonuclar.secildi.astype(bool)].dropna(subset=["y"])
    for lig, g in d.groupby("lig"):
        oranli = g[g.oran > 1]
        getiri = (np.where(oranli.y == 1, oranli.oran, 0).sum() / len(oranli) - 1) if len(oranli) else 0
        if (len(g) >= LIG_MIN_MAC and g.y.mean() < LIG_MIN_ISABET) or \
           (len(oranli) >= LIG_MIN_ORANLI and getiri < LIG_MIN_GETIRI):
            out.add(lig)
    return out
