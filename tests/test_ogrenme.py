import numpy as np
import pandas as pd
import pytest

from tahmin.ogrenme import Duzeltici, hata_ozeti, hata_raporu, kaydet, yukle


def _fazla_emin(n=3000, seed=0):
    """Gerçek olasılık q; sistem fazla emin: logit'i 1.6 kat abartıyor ve Lig A'da 0.3 fazla."""
    rng = np.random.default_rng(seed)
    q = rng.uniform(0.2, 0.8, n)
    y = (rng.uniform(size=n) < q).astype(int)
    lig = np.where(rng.uniform(size=n) < 0.5, "A", "B")
    z = np.log(q / (1 - q)) * 1.6 + np.where(lig == "A", 0.3, 0.0)
    p = 1 / (1 + np.exp(-z))
    return pd.DataFrame({"pazar": "MS 2.5 Ust", "lig": lig, "y": y, "Atlas": p, "Nabiz": q, "Kivilcim": p})


def test_fazla_emin_sistemi_duzeltir_ve_brier_iyilesir():
    egitim, test = _fazla_emin(seed=1), _fazla_emin(seed=2)
    d = Duzeltici().fit(egitim)
    a, b = d.ab[("Atlas", "MS 2.5 Ust")]
    assert b < 0.8                                  # fazla eminliği yakaladı
    assert d.lig[("Atlas", "MS 2.5 Ust", "A")] < d.lig[("Atlas", "MS 2.5 Ust", "B")]  # A'daki fazlalığı
    yeni = d.tablo_uygula(test)
    br = lambda x, m: np.mean((x[m] - x.y) ** 2)
    assert br(yeni, "Atlas") < br(test, "Atlas")
    assert br(yeni, "Nabiz") == pytest.approx(br(test, "Nabiz"), abs=2e-3)  # zaten doğruysa bozmaz


def test_az_veride_dokunmaz():
    d = Duzeltici().fit(_fazla_emin(n=100))
    assert d.uygula("Atlas", "MS 2.5 Ust", "A", 0.7) == pytest.approx(0.7)


def test_kg_yok_kg_vara_tutarli():
    t = _fazla_emin().assign(pazar="KG Var")
    d = Duzeltici().fit(t)
    t2 = pd.concat([t.head(5), t.head(5).assign(pazar="KG Yok", Atlas=1 - t.head(5).Atlas,
                                                   Nabiz=1 - t.head(5).Nabiz, Kivilcim=1 - t.head(5).Kivilcim)])
    u = d.tablo_uygula(t2)
    assert np.allclose(u.Atlas.iloc[:5].to_numpy() + u.Atlas.iloc[5:].to_numpy(), 1)


def test_hata_raporu_nerede_yanildigini_soyler():
    r = hata_raporu(_fazla_emin())
    a = r[(r.sistem == "Atlas") & (r.lig == "A")].iloc[0]
    assert a.sapma_puan > 3                          # A liginde fazla tahmin
    assert any("Atlas · A · MS 2.5 Ust" in s for s in hata_ozeti(r))


def test_kaydet_yukle(tmp_path):
    d = Duzeltici().fit(_fazla_emin())
    o = {"tarih": pd.Timestamp("2026-12-14"), "ayarlar": {"Serie A": {"Nabiz": {"son_n": 12}}},
         "duzeltici": d, "ozet": ["x"]}
    kaydet(o, tmp_path / "o.json")
    y = yukle(tmp_path / "o.json")
    assert y["ayarlar"]["Serie A"]["Nabiz"]["son_n"] == 12
    assert y["duzeltici"].uygula("Atlas", "MS 2.5 Ust", "A", 0.7) == pytest.approx(d.uygula("Atlas", "MS 2.5 Ust", "A", 0.7))


def test_ust_model_ogrenir_ve_kaydedilir(tmp_path):
    import numpy as np
    import pandas as pd
    from tahmin.ust_model import UstModel
    rng = np.random.default_rng(5)
    n = 800
    q = rng.uniform(0.3, 0.8, n)
    y = (rng.uniform(size=n) < q).astype(float)
    t = pd.DataFrame({"pazar": "MS 2.5 Ust", "y": y, "Atlas": q, "Nabiz": np.clip(q + rng.normal(0, .15, n), .05, .95),
                      "Kivilcim": rng.uniform(0.3, 0.8, n)})
    u = UstModel().fit(t)
    w = u.w["MS 2.5 Ust"]
    assert w[1] > w[3]  # isabetli sistem daha çok ağırlık alır
    p = u.tahmin({"Atlas": {"MS 2.5 Ust": .7}, "Nabiz": {"MS 2.5 Ust": .7}, "Kivilcim": {"MS 2.5 Ust": .5}})
    assert 0.5 < p["MS 2.5 Ust"] < 0.85
    assert u.tahmin({"Atlas": None, "Nabiz": {}, "Kivilcim": {}}) == {}
