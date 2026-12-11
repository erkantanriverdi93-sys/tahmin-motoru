"""Uygulama (app/index.html) ile motorun aynı kuralları kullandığını kontrol eder."""
import json
import re
from pathlib import Path

from tahmin.konsey import EV_ESIK, TUTAR_PAYI
from tahmin.pazarlar import BASLANGIC_ESIK, BASLANGIC_UZMAN

HTML = (Path(__file__).parents[1] / "app" / "index.html").read_text(encoding="utf-8")
KISA = {"a": "Atlas", "b": "Nabiz", "c": "Kivilcim"}


def _js_obj(ad: str) -> dict:
    m = re.search(rf"const {ad}=(\{{[^;]*?\}});", HTML)
    assert m, f"{ad} uygulamada bulunamadı"
    return json.loads(m.group(1))


def test_esikler_ayni():
    assert _js_obj("CUT") == BASLANGIC_ESIK


def test_uzmanlar_ayni():
    assert {k: KISA[v] for k, v in _js_obj("UZ").items()} == BASLANGIC_UZMAN


def test_ev_esigi_ayni():
    assert f"1.{int(EV_ESIK * 100):02d}/p" in HTML          # en az @x
    assert f">=0.{int(EV_ESIK * 100):02d}" in HTML.replace(" ", "")


def test_tutar_paylari_ayni():
    m = re.search(r"const F=\{Yesil:([\d.]+),Turuncu:([\d.]+),Kirmizi:([\d.]+)", HTML)
    assert m and [float(x) for x in m.groups()] == [TUTAR_PAYI["yesil"], TUTAR_PAYI["turuncu"], TUTAR_PAYI["kirmizi"]]


def test_sheet_kolonlari_ayni():
    # Uygulama Hafta'da Atlas'ı O (14), Nabız'ı W (22), Kıvılcım'ı AF (31) sütunundan okur
    m = re.search(r"const MOD=\{a:\{off:(\d+).*?b:\{off:(\d+).*?c:\{off:(\d+)", HTML)
    assert m and [int(x) for x in m.groups()] == [14, 22, 31]
