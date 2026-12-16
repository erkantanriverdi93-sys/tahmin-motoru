"""Komut satırı.

  python -m tahmin indir   --veri DATA
  python -m tahmin hafta   --veri DATA --fikstur hafta.csv [--ayarlar ayar.json] [--isabet isabet.csv] --cikti cikti/
  python -m tahmin kalibre --tahminler sonuclar.csv [--ayarlar ayar.json] --cikti ayar.json [--sadece-uzman]
  python -m tahmin ogren   --veri DATA --cikti ogrenme.json   (kendini yenileme; ~2 dk)
  python -m tahmin backtest --veri DATA --cikti bt/
  python -m tahmin rapor   --tahminler isabet.csv [--ayarlar ayar.json]   (en çok yanılınan 3 durum)
  python -m tahmin denetim --tahminler isabet.csv [--ayarlar ayar.json] [--onceki denetim.json] --cikti denetim.json
  (hafta komutuna --denetim denetim.json verilirse düzeltmeler uygulanır)
  python -m tahmin kontrol --veri DATA [--fikstur hafta.csv] [--ayarlar ayar.json] [--denetim denetim.json]
                           [--ogrenme ogrenme.json] [--cikti kontrol.json]
  (ön kontrol: girdilerdeki hataları bulur, güvenli olanları düzeltir; kritik hatada çıkış kodu 2.
   ogren ve hafta komutları bunu kendiliğinden önce çalıştırır; kapatmak için --kontrolsuz)
"""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from . import backtest as bt
from .kalibrasyon import guncelle
from .konsey import zayif_ligler
from .ogrenme import kaydet, ogren
from .ogrenme import yukle as ogrenme_yukle
from .sheet import ayar_oku, ayar_yaz, fikstur_oku, hafta_hesapla
from .denetim import denetle
from .denetim import yukle as denetim_yukle
from .onkontrol import kontrol
from .veri import fikstur_oranlari, hepsini_oku, indir

SEZONLAR = ["2324", "2425", "2526", "2627"]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tahmin")
    ap.add_argument("komut", choices=["indir", "hafta", "ogren", "kalibre", "backtest", "rapor", "denetim", "kontrol"])
    ap.add_argument("--veri", type=Path)
    ap.add_argument("--fikstur", type=Path)
    ap.add_argument("--ayarlar", type=Path)
    ap.add_argument("--tahminler", type=Path)
    ap.add_argument("--ogrenme", type=Path, help="ogren komutunun çıktısı (ogrenme.json)")
    ap.add_argument("--isabet", type=Path, help="Isabet CSV (lig,y,oran,secildi): zayıf ligleri gizler")
    ap.add_argument("--denetim", type=Path, help="denetim.json: denetim biriminin düzeltmeleri")
    ap.add_argument("--onceki", type=Path, help="önceki denetim.json")
    ap.add_argument("--cikti", type=Path)
    ap.add_argument("--sezonlar", default=",".join(SEZONLAR))
    ap.add_argument("--sadece-uzman", action="store_true", help="kalibre: eşiği değiştirme, sadece uzmanı yenile")
    ap.add_argument("--kontrolsuz", action="store_true", help="ogren/hafta öncesi ön kontrolü atla")
    a = ap.parse_args(argv)

    if a.komut == "kontrol" or (a.komut in ("ogren", "hafta") and not a.kontrolsuz):
        r = kontrol(a.veri, a.fikstur if a.komut != "ogren" else None, a.ayarlar if a.komut != "ogren" else None,
                    a.denetim, a.ogrenme if a.komut != "ogren" else None)
        print("\n".join(r.satirlar()))
        hedef = a.cikti if a.komut == "kontrol" else (a.cikti / "kontrol.json" if a.komut == "hafta" else None)
        if hedef:
            hedef.parent.mkdir(parents=True, exist_ok=True)
            hedef.write_text(json.dumps(r.sozluk(), ensure_ascii=False, indent=1))
        if r.kritik:
            sys.exit(2)
        if a.komut == "kontrol":
            return

    if a.komut == "indir":
        indir(a.veri, a.sezonlar.split(","))
    elif a.komut == "hafta":
        a.cikti.mkdir(parents=True, exist_ok=True)
        zayif = zayif_ligler(pd.read_csv(a.isabet)) if a.isabet else set()
        og = ogrenme_yukle(a.ogrenme) if a.ogrenme and a.ogrenme.exists() else None
        try:
            oranlar = fikstur_oranlari()
        except Exception as e:  # ağ yoksa piyasasız devam
            print("piyasa oranlari alinamadi:", e)
            oranlar = {}
        tablo, oneriler = hafta_hesapla(hepsini_oku(a.veri), fikstur_oku(a.fikstur), ayar_oku(a.ayarlar), zayif, og, oranlar,
                                         denetim_yukle(a.denetim))
        tablo.to_csv(a.cikti / "hafta_L_AN.csv", index=False)
        (a.cikti / "oneriler.json").write_text(json.dumps(oneriler, ensure_ascii=False, indent=1))
        print(f"{len(tablo)} satir, {len(oneriler)} oneri -> {a.cikti}")
    elif a.komut == "ogren":
        o = ogren(hepsini_oku(a.veri), pd.Timestamp.today().normalize())
        kaydet(o, a.cikti)
        o["rapor"].round(4).to_csv(a.cikti.with_suffix(".hata.csv"), index=False)
        print("\n".join(o["ozet"]))
    elif a.komut == "kalibre":
        sonuc = pd.read_csv(a.tahminler)
        yeni, log = guncelle(sonuc, ayar_oku(a.ayarlar), esik_ayarla=not a.sadece_uzman)
        ayar_yaz(yeni, a.cikti)
        for d in log:
            print(json.dumps(asdict(d), ensure_ascii=False))
    elif a.komut == "rapor":
        from .rapor import neden_tutmadi
        satirlar = neden_tutmadi(pd.read_csv(a.tahminler), ayar_oku(a.ayarlar))
        print("\n".join(satirlar) if satirlar else "belirgin hata yok")
    elif a.komut == "denetim":
        onceki = json.loads(a.onceki.read_text()) if a.onceki and a.onceki.exists() else None
        sonuc = denetle(pd.read_csv(a.tahminler), onceki, ayar_oku(a.ayarlar))
        a.cikti.write_text(json.dumps(sonuc, ensure_ascii=False, indent=1))
        print("\n".join(sonuc["bulgular"]))
    elif a.komut == "backtest":
        a.cikti.mkdir(parents=True, exist_ok=True)
        t = bt.tahminler(hepsini_oku(a.veri), "2024-07-01")
        t.to_csv(a.cikti / "tahminler.csv", index=False)
        print(bt.brier_tablosu(t).round(4))
        for ad, ayar in (("sabit", None), ("kalibre", bt.haftalik_kalibrasyon(t))):
            g, r = bt.rapor(bt.konsey_sec(t, ayar))
            print(f"\n{ad}\n", g.round(3), "\n", r.round(3))


if __name__ == "__main__":
    main()
