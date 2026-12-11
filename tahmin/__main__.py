"""Komut satırı.

  python -m tahmin indir   --veri DATA
  python -m tahmin hafta   --veri DATA --fikstur hafta.csv [--ayarlar ayar.json] [--isabet isabet.csv] --cikti cikti/
  python -m tahmin kalibre --tahminler sonuclar.csv [--ayarlar ayar.json] --cikti ayar.json
  python -m tahmin backtest --veri DATA --cikti bt/
"""
import argparse
import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from . import backtest as bt
from .kalibrasyon import guncelle
from .konsey import zayif_ligler
from .sheet import ayar_oku, ayar_yaz, fikstur_oku, hafta_hesapla
from .veri import hepsini_oku, indir

SEZONLAR = ["2324", "2425", "2526", "2627"]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tahmin")
    ap.add_argument("komut", choices=["indir", "hafta", "kalibre", "backtest"])
    ap.add_argument("--veri", type=Path)
    ap.add_argument("--fikstur", type=Path)
    ap.add_argument("--ayarlar", type=Path)
    ap.add_argument("--tahminler", type=Path)
    ap.add_argument("--isabet", type=Path, help="Isabet CSV (lig,y,oran,secildi): zayıf ligleri gizler")
    ap.add_argument("--cikti", type=Path)
    ap.add_argument("--sezonlar", default=",".join(SEZONLAR))
    a = ap.parse_args(argv)

    if a.komut == "indir":
        indir(a.veri, a.sezonlar.split(","))
    elif a.komut == "hafta":
        a.cikti.mkdir(parents=True, exist_ok=True)
        zayif = zayif_ligler(pd.read_csv(a.isabet)) if a.isabet else set()
        tablo, oneriler = hafta_hesapla(hepsini_oku(a.veri), fikstur_oku(a.fikstur), ayar_oku(a.ayarlar), zayif)
        tablo.to_csv(a.cikti / "hafta_L_AN.csv", index=False)
        (a.cikti / "oneriler.json").write_text(json.dumps(oneriler, ensure_ascii=False, indent=1))
        print(f"{len(tablo)} satir, {len(oneriler)} oneri -> {a.cikti}")
    elif a.komut == "kalibre":
        sonuc = pd.read_csv(a.tahminler)
        yeni, log = guncelle(sonuc, ayar_oku(a.ayarlar))
        ayar_yaz(yeni, a.cikti)
        for d in log:
            print(json.dumps(asdict(d), ensure_ascii=False))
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
