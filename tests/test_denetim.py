import numpy as np
import pandas as pd

from tahmin.denetim import denetle, kaydir, uygula


def _veri(sapma, n=400, tohum=1):
    r = np.random.default_rng(tohum)
    p = r.uniform(0.4, 0.8, n)
    y = (r.random(n) < np.clip(p + sapma, 0, 1)).astype(int)
    t = pd.date_range("2026-10-20", periods=n, freq="3h")
    return pd.DataFrame({"tarih": t.strftime("%d.%m.%Y"), "lig": "Premier League", "pazar": "MS 2.5 Ust",
                         "y": y, "Atlas": p, "Nabiz": p, "Kivilcim": p})


def test_sans_duzeltmez():
    s = denetle(_veri(0.0), bugun="2026-12-12")
    assert not any(k.startswith("Atlas|MS 2.5 Ust") for k in s["duzeltme"])
    assert any(r[8] == "Şans" for r in s["kayit"])


def test_gercek_sapma_sinirli_duzeltir():
    s = denetle(_veri(-0.15), bugun="2026-12-12")
    b = s["duzeltme"]["Atlas|MS 2.5 Ust|*"]
    assert -0.10 - 1e-9 <= b < 0  # haftada en fazla 0,10
    assert any("fazla iyimser" in x for x in s["bulgular"])


def test_az_veri_bekler():
    s = denetle(_veri(-0.3, n=15), bugun="2026-12-12")
    assert s["duzeltme"] == {}


def test_uygula():
    d = {"Atlas|MS 2.5 Ust|*": -0.1}
    assert uygula(d, "Atlas", "MS 2.5 Ust", "E0", 0.6) < 0.6
    assert uygula(d, "Nabiz", "MS 2.5 Ust", "E0", 0.6) == 0.6
    assert abs(kaydir(0.5, 0.0) - 0.5) < 1e-12
