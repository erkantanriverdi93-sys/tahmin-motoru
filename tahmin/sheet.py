"""Sheet ile alışveriş: Hafta satırları (O–AN), Model Ayarlari ve konsey çıktısı.

Motor Sheet'e kendisi bağlanmaz. Zamanlanmış görev Sheet'ten CSV okur,
motoru çalıştırır ve çıkan değerleri aynı sütunlara yazar.
"""
import csv
import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from .denetim import uygula as denetim_uygula

from .isimler import lig_esle, takim_esle
from .ust_model import UST_PAZARLAR
from .kupa import kupa_mi, kupa_tahmin, takim_bul
from .konsey import Ayarlar, degerlendir, gunluk_dagit
from .motor import Motor
from .pazarlar import HAFTA_PAZARLAR
from .piyasa import piyasa_olasiligi

HAFTA_KOLON = (
    ["Beklenen gol", "xG (ev-dep)"]
    + HAFTA_PAZARLAR
    + [f"S {p}" for p in HAFTA_PAZARLAR] + ["S not"]
    + [f"T {p}" for p in HAFTA_PAZARLAR] + ["T not"]
    + [f"U {p}" for p in UST_PAZARLAR]   # Hafta AO–AQ: üst model (Uzman)
)


def ayar_oku(yol: Path | None) -> Ayarlar:
    if not yol or not Path(yol).exists():
        return Ayarlar()
    d = json.loads(Path(yol).read_text())
    return Ayarlar(d["uzman"], d["esik"])


def ayar_yaz(ayar: Ayarlar, yol: Path) -> None:
    Path(yol).write_text(json.dumps(asdict(ayar), ensure_ascii=False, indent=1))


def _tarih(s: str) -> pd.Timestamp:
    return pd.to_datetime(s, dayfirst=True)


def _motor(motorlar: dict, gecmis: pd.DataFrame, lig: str, gun: pd.Timestamp, ogrenme: dict | None) -> Motor:
    anahtar = (lig, gun)
    if anahtar not in motorlar:
        motorlar[anahtar] = Motor(((ogrenme or {}).get("ayarlar") or {}).get(lig)).fit(gecmis[gecmis.lig == lig], gun)
    return motorlar[anahtar]


def _ust(ogrenme: dict | None, olas: dict, satir: dict) -> dict:
    um = (ogrenme or {}).get("ust")
    u = um.tahmin(olas) if um else {}
    for p, v in u.items():
        satir[f"U {p}"] = round(v, 3)
    return u


def _satir_doldur(satir: dict, olas: dict, xg, satir_piyasa: bool, kupa: bool = False) -> None:
    if xg:
        satir["Beklenen gol"] = round(sum(xg), 2)
        satir["xG (ev-dep)"] = f"{xg[0]:.2f}-{xg[1]:.2f}"
    for pfx, m in (("", "Atlas"), ("S ", "Nabiz"), ("T ", "Kivilcim")):
        for p in HAFTA_PAZARLAR:
            if olas[m]:
                satir[pfx + p] = round(olas[m][p], 3)
    ek = (" +piyasa" if satir_piyasa else "") + (" kupa" if kupa else "")
    satir["S not"] = ("S NB" + ek) if olas["Nabiz"] else "S az veri"
    satir["T not"] = ("T ham" + ek) if olas["Kivilcim"] else "T az veri"


def hafta_hesapla(gecmis: pd.DataFrame, fikstur: pd.DataFrame, ayar: Ayarlar,
                  zayif: set[str] | None = None, ogrenme: dict | None = None,
                  oranlar: dict | None = None, denetim: dict | None = None) -> tuple[pd.DataFrame, list]:
    """fikstur: Tarih, Saat, Lig, Ev Sahibi, Deplasman (Sheet Hafta A–E).
    zayif: önerisi gizlenecek ligler (Sheet'teki lig adlarıyla).
    ogrenme: ogrenme.ogren/yukle çıktısı; lig bazında sistem ayarları ve hata düzeltmesi uygulanır.
    oranlar: veri.fikstur_oranlari çıktısı; varsa sistemler piyasanın beklenen golüne doğru çekilir.
    Döner: (Hafta L–AN değerleri, konsey önerileri; maç başına en fazla 2)."""
    motorlar: dict = {}
    satirlar, oneriler = [], []
    gunluk: dict = {}
    for r in fikstur.itertuples(index=False):
        tarih, saat, lig_ad, ev_ad, dep_ad = r[:5]
        satir = {k: "" for k in HAFTA_KOLON}
        lig = lig_esle(str(lig_ad))
        if lig is None and kupa_mi(str(lig_ad)):
            gun = _tarih(tarih).normalize()
            te, td = takim_bul(str(ev_ad), gecmis, gun), takim_bul(str(dep_ad), gecmis, gun)
            if not te or not td:
                satir["S not"] = satir["T not"] = f"kupa: takim bulunamadi: {ev_ad if not te else dep_ad}"
                satirlar.append(satir)
                continue
            me = [_motor(motorlar, gecmis, l, gun, ogrenme) for l in (te[0], td[0])]
            olas, xg = kupa_tahmin(me[0], me[1], te[1], td[1], te[0], td[0],
                                   gecmis[gecmis.lig == te[0]], gecmis[gecmis.lig == td[0]], gun)
            _satir_doldur(satir, olas, xg, False, kupa=True)
            u = _ust(ogrenme, olas, satir)
            satirlar.append(satir)
            if str(lig_ad) not in (zayif or set()):
                gunluk.setdefault(tarih, {})[(saat, lig_ad, ev_ad, dep_ad)] = degerlendir(olas, ayar, ust=u)
            continue
        if lig is None:
            satir["S not"] = satir["T not"] = "lig verisi yok"
            satirlar.append(satir)
            continue
        lg = gecmis[gecmis.lig == lig]
        adlar = sorted(set(lg.ev) | set(lg.dep))
        ev, dep = takim_esle(str(ev_ad), adlar), takim_esle(str(dep_ad), adlar)
        if not ev or not dep:
            satir["S not"] = satir["T not"] = f"takim eslesmedi: {ev_ad if not ev else dep_ad}"
            satirlar.append(satir)
            continue
        gun = _tarih(tarih).normalize()
        motor = _motor(motorlar, gecmis, lig, gun, ogrenme)
        o25 = (oranlar or {}).get((_tarih(tarih).strftime("%d.%m.%Y"), ev, dep))
        p_piy = piyasa_olasiligi(*o25) if o25 else None
        olas = motor.tahmin(ev, dep, p_piy)
        satir_piyasa = p_piy is not None
        if ogrenme or denetim:
            d = ogrenme["duzeltici"] if ogrenme else None
            for m, o in olas.items():
                if o:
                    for p in HAFTA_PAZARLAR:
                        if d:
                            o[p] = d.uygula(m, p, lig, o[p])
                        o[p] = denetim_uygula(denetim, m, p, lig, o[p])
                    o["KG Yok"] = 1 - o["KG Var"]
        xg = motor.modeller["Atlas"].lambdalar(ev, dep)
        _satir_doldur(satir, olas, xg, satir_piyasa)
        u = _ust(ogrenme, olas, satir)
        satirlar.append(satir)
        if str(lig_ad) not in (zayif or set()):
            gunluk.setdefault(tarih, {})[(saat, lig_ad, ev_ad, dep_ad)] = degerlendir(olas, ayar, ust=u)
    for tarih, gun in gunluk.items():
        for (saat, lig_ad, ev_ad, dep_ad), liste in gunluk_dagit(gun).items():
            for o in liste:
                oneriler.append({"tarih": tarih, "saat": saat, "lig": lig_ad, "ev": ev_ad, "dep": dep_ad,
                                 **asdict(o)})
    return pd.DataFrame(satirlar, columns=HAFTA_KOLON), oneriler


def fikstur_oku(yol: Path) -> pd.DataFrame:
    with open(yol, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    if rows and rows[0][0].strip().lower() == "tarih":
        rows = rows[1:]
    return pd.DataFrame([r[:5] for r in rows if len(r) >= 5 and r[0]],
                        columns=["Tarih", "Saat", "Lig", "Ev Sahibi", "Deplasman"])
