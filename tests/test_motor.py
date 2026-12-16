import numpy as np
import pandas as pd
import pytest

from tahmin.atlas import Atlas
from tahmin.dagilim import matristen_pazarlar, poisson_vektor, ust_olasilik_nb, ust_olasilik_poisson
from tahmin.isimler import takim_esle
from tahmin.kalibrasyon import MAX_ADIM, MIN_MAC, guncelle
from tahmin.kivilcim import Kivilcim
from tahmin.konsey import Ayarlar, degerlendir, en_az_oran, en_iyi, renk, tutar
from tahmin.motor import Motor
from tahmin.nabiz import Nabiz
from tahmin.pazarlar import BASLANGIC_ESIK, BASLANGIC_UZMAN, MODELLER, PAZARLAR


def sahte_lig(n_takim=10, tur=4, seed=0):
    """Bilinen güçlerle sentetik lig: takım 0 en güçlü atak."""
    rng = np.random.default_rng(seed)
    takimlar = [f"T{i}" for i in range(n_takim)]
    att = np.linspace(0.4, -0.4, n_takim)
    rows, gun = [], pd.Timestamp("2025-08-01")
    for _ in range(tur):
        for i in range(n_takim):
            for j in range(n_takim):
                if i == j:
                    continue
                lam, mu = np.exp(0.25 + att[i]), np.exp(att[j])
                eg, dg = rng.poisson(lam), rng.poisson(mu)
                ei, di = rng.binomial(eg, 0.45), rng.binomial(dg, 0.45)
                rows.append(dict(tarih=gun, lig="Test", ev=takimlar[i], dep=takimlar[j],
                                 evg=eg, depg=dg, eviy=ei, depiy=di, ust25_oran=1.9,
                                 alt25_oran=1.9, ust25_kapanis=1.9))
                gun += pd.Timedelta(hours=8)
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def lig():
    return sahte_lig()


SON = pd.Timestamp("2025-12-15")


# --- dağılımlar -------------------------------------------------------------

def test_poisson_ust_bilinen_deger():
    # P(X>=3 | lam=2.5) = 1 - e^-2.5(1 + 2.5 + 3.125)
    beklenen = 1 - np.exp(-2.5) * (1 + 2.5 + 2.5 ** 2 / 2)
    assert ust_olasilik_poisson(2.5, 2.5) == pytest.approx(beklenen)


def test_nb_buyuk_r_poissona_yakinsar():
    assert ust_olasilik_nb(2.7, 1e6, 2.5) == pytest.approx(ust_olasilik_poisson(2.7, 2.5), abs=1e-4)


def test_nb_asiri_dagilim_kuyrugu_kalinlastirir():
    assert ust_olasilik_nb(2.7, 5, 5.5) > ust_olasilik_poisson(2.7, 5.5)


def test_matris_pazarlari_monoton():
    m = np.outer(poisson_vektor(1.6), poisson_vektor(1.2))
    p = matristen_pazarlar(m)
    seri = [p[f"MS {k}.5 Ust"] for k in (2, 3, 4, 5, 6)]
    assert all(a > b for a, b in zip(seri, seri[1:]))
    assert p["KG Var"] == pytest.approx((1 - np.exp(-1.6)) * (1 - np.exp(-1.2)), rel=1e-3)


# --- modeller ---------------------------------------------------------------

@pytest.mark.parametrize("Model", [Atlas, Nabiz, Kivilcim])
def test_model_olasiliklari_gecerli(lig, Model):
    t = Model().fit(lig, SON).tahmin("T0", "T9")
    for p in ["KG Var", "IY 1.5 Ust", "IY 2.5 Ust"] + [f"MS {k}.5 Ust" for k in range(2, 7)]:
        assert 0 <= t[p] <= 1
    assert t["IY 1.5 Ust"] > t["IY 2.5 Ust"]
    assert t["MS 2.5 Ust"] > t["MS 3.5 Ust"] > t["MS 6.5 Ust"]


def test_atlas_guclu_takimi_bulur(lig):
    a = Atlas().fit(lig, SON)
    assert a.att["T0"] > a.att["T9"]
    lam, mu = a.lambdalar("T0", "T9")
    assert lam > mu
    assert a.home > 0  # ev avantajı öğrenildi


def test_atlas_ayni_girdi_ayni_cikti(lig):
    assert Atlas().fit(lig, SON).tahmin("T3", "T5") == Atlas().fit(lig, SON).tahmin("T3", "T5")


def test_gelecek_veriyi_kullanmaz(lig):
    kesim = lig.tarih.iloc[len(lig) // 2]
    a1 = Atlas().fit(lig, kesim).tahmin("T0", "T1")
    a2 = Atlas().fit(lig[lig.tarih < kesim], kesim).tahmin("T0", "T1")
    assert a1["MS 2.5 Ust"] == pytest.approx(a2["MS 2.5 Ust"])


def test_az_veride_tahmin_yok(lig):
    yeni = pd.concat([lig, lig.iloc[:1].assign(ev="Yeni", tarih=SON - pd.Timedelta(days=1))])
    for M in (Atlas, Nabiz, Kivilcim):
        assert M().fit(yeni, SON).tahmin("Yeni", "T1") is None


def test_motor_kg_yok_turetir(lig):
    o = Motor().fit(lig, SON).tahmin("T0", "T9")
    for m in MODELLER:
        assert o[m]["KG Yok"] == pytest.approx(1 - o[m]["KG Var"])


# --- konsey -----------------------------------------------------------------

def _olas(**ov):
    taban = {p: 0.0 for p in PAZARLAR}
    return {m: {**taban, **ov.get(m, {})} for m in MODELLER}


def test_sadece_uzman_esigi_gecince_oneri():
    # MS 2.5 uzmanı Atlas; Nabız ve Kıvılcım geçse de Atlas geçmezse öneri yok
    o = _olas(Nabiz={"MS 2.5 Ust": 0.9}, Kivilcim={"MS 2.5 Ust": 0.9}, Atlas={"MS 2.5 Ust": 0.59})
    assert not [x for x in degerlendir(o, Ayarlar()) if x.pazar == "MS 2.5 Ust"]


@pytest.mark.parametrize("oylar,beklenen", [(3, "yesil"), (2, "turuncu"), (1, "kirmizi")])
def test_renk(oylar, beklenen):
    vals = [0.7] * oylar + [0.1] * (3 - oylar)
    o = _olas(Atlas={"MS 2.5 Ust": vals[0]}, Nabiz={"MS 2.5 Ust": vals[1]}, Kivilcim={"MS 2.5 Ust": vals[2]})
    x = [x for x in degerlendir(o, Ayarlar()) if x.pazar == "MS 2.5 Ust"][0]
    assert x.renk == beklenen == renk(oylar)


def test_ev_kontrolu_ve_en_az_oran():
    o = _olas(Atlas={"MS 2.5 Ust": 0.65})
    dusuk = degerlendir(o, Ayarlar(), {"MS 2.5 Ust": 1.55})[0]   # 0.65*1.55-1 = 0.0075
    yuksek = degerlendir(o, Ayarlar(), {"MS 2.5 Ust": 1.70})[0]  # 0.105
    assert dusuk.deger_yok and not yuksek.deger_yok
    assert dusuk.en_az_oran == en_az_oran(0.65) == pytest.approx(1.62, abs=0.01)


def test_tutar_renk_ve_bakiye():
    o = _olas(Atlas={"MS 2.5 Ust": 0.7})
    x = degerlendir(o, Ayarlar())[0]  # kırmızı -> çeyrek
    assert tutar(x, 20, 100) == 5
    assert tutar(x, 20, 3) == 3       # bakiye kontrolü
    assert tutar(x, 20, -5) == 0


def test_en_iyi_5():
    o = [(i, degerlendir(_olas(Atlas={"MS 2.5 Ust": 0.6 + i / 100}), Ayarlar())[0]) for i in range(8)]
    top = en_iyi(o, 5, "Atlas")
    assert [m for m, _ in top] == [7, 6, 5, 4, 3]


def test_baslangic_ayarlari_kurallarla_ayni():
    assert BASLANGIC_ESIK["KG Var"] == 0.58 and BASLANGIC_ESIK["MS 6.5 Ust"] == 0.06
    assert BASLANGIC_UZMAN["MS 3.5 Ust"] == "Atlas" and BASLANGIC_UZMAN["IY 2.5 Ust"] == "Nabiz"
    assert BASLANGIC_UZMAN["KG Yok"] == "Kivilcim"


# --- kalibrasyon ------------------------------------------------------------

def _sonuclar(n, pazar="MS 2.5 Ust", iyi="Nabiz", seed=1):
    rng = np.random.default_rng(seed)
    gercek = rng.uniform(0.3, 0.9, n)
    y = (rng.uniform(size=n) < gercek).astype(int)
    d = {"pazar": pazar, "y": y, "oran": np.nan}
    for m in MODELLER:
        d[m] = gercek if m == iyi else np.clip(gercek + rng.normal(0, 0.25, n), 0.01, 0.99)
    return pd.DataFrame(d)


def test_kalibrasyon_az_veride_dokunmaz():
    yeni, log = guncelle(_sonuclar(MIN_MAC - 1), Ayarlar())
    assert yeni.uzman == Ayarlar().uzman and yeni.esik == Ayarlar().esik and not log


def test_kalibrasyon_en_iyi_brieri_uzman_yapar_ve_adim_sinirli():
    yeni, log = guncelle(_sonuclar(400), Ayarlar())
    assert yeni.uzman["MS 2.5 Ust"] == "Nabiz"
    assert abs(yeni.esik["MS 2.5 Ust"] - 0.60) <= MAX_ADIM + 1e-9
    assert log and log[0].yeni_uzman == "Nabiz"


# --- isim eşleme ------------------------------------------------------------

@pytest.mark.parametrize("sheet,fd", [("Fenerbahçe", "Fenerbahce"), ("Başakşehir", "Buyuksehyr"),
                                      ("Man. City", "Man City"), ("Bayern Münih", "Bayern Munich"),
                                      ("B. Dortmund", "Dortmund"), ("Çorum FK", "Corum")])
def test_takim_esle(sheet, fd):
    adaylar = ["Fenerbahce", "Buyuksehyr", "Man City", "Man United", "Bayern Munich", "Dortmund", "Corum"]
    assert takim_esle(sheet, adaylar) == fd


def test_takim_esle_yanlis_eslemez():
    assert takim_esle("Paris FC", ["Paris SG", "Lens"]) is None


@pytest.mark.parametrize("ad,lig", [("2. Bundesliga", "2. Bundesliga"), ("Belcika Pro League", "Belcika"),
                                    ("Süper Lig", "Super Lig"), ("Avrupa Ligi", None)])
def test_lig_esle(ad, lig):
    from tahmin.isimler import lig_esle
    assert lig_esle(ad) == lig


# --- günlük dağıtım ve zayıf lig ---------------------------------------------

from tahmin.konsey import Oneri, aile, gunluk_dagit, zayif_ligler


def _o(pazar, p, oy=1):
    return Oneri(pazar, "Atlas", p, 0.5, oy, renk(oy), 1.0)


def test_mac_basina_en_fazla_iki_ve_aile_basina_bir():
    gun = {"A": [_o("KG Var", .7, 3), _o("MS 2.5 Ust", .8, 3), _o("MS 3.5 Ust", .5, 2), _o("IY 1.5 Ust", .5, 1)]}
    s = gunluk_dagit(gun)["A"]
    assert len(s) == 2 and len({aile(o.pazar) for o in s}) == 2
    assert {o.pazar for o in s} == {"KG Var", "MS 2.5 Ust"}


def test_onerisiz_kalan_pazar_bos_yere_eklenir():
    gun = {"A": [_o("MS 2.5 Ust", .8, 3), _o("KG Var", .7, 3), _o("IY 1.5 Ust", .6, 1)],
           "B": [_o("MS 2.5 Ust", .7, 2), _o("IY 1.5 Ust", .5, 1)]}
    s = gunluk_dagit(gun)
    assert any(o.pazar == "IY 1.5 Ust" for o in s["B"])  # A dolu, B'de yer var


def test_zayif_lig():
    import pandas as pd
    kotu = pd.DataFrame({"lig": "X", "y": [1] * 20 + [0] * 40, "oran": float("nan"), "secildi": 1})
    iyi = pd.DataFrame({"lig": "Y", "y": [1] * 40 + [0] * 20, "oran": float("nan"), "secildi": 1})
    zararli = pd.DataFrame({"lig": "Z", "y": [1] * 20 + [0] * 20, "oran": 1.8, "secildi": 1})  # getiri −%10
    az = pd.DataFrame({"lig": "W", "y": [0] * 10, "oran": float("nan"), "secildi": 1})
    assert zayif_ligler(pd.concat([kotu, iyi, zararli, az])) == {"X", "Z"}


# --- piyasa ----------------------------------------------------------------

from tahmin.piyasa import carpan, piyasa_lambda, piyasa_olasiligi


def test_piyasa_olasiligi_marji_cikarir():
    p = piyasa_olasiligi(1.80, 2.00)
    assert p == pytest.approx((1 / 1.8) / (1 / 1.8 + 1 / 2.0))
    assert piyasa_olasiligi(float("nan"), 2.0) is None


def test_piyasa_lambda_ters_cevirir():
    lam = piyasa_lambda(0.55)
    assert ust_olasilik_poisson(lam, 2.5) == pytest.approx(0.55, abs=1e-6)


def test_piyasaya_dogru_ceker(lig):
    m = Motor().fit(lig, SON)
    ham = m.tahmin("T0", "T9")["Atlas"]["MS 2.5 Ust"]
    yuksek = m.tahmin("T0", "T9", p_piyasa=0.85)["Atlas"]["MS 2.5 Ust"]
    dusuk = m.tahmin("T0", "T9", p_piyasa=0.30)["Atlas"]["MS 2.5 Ust"]
    assert dusuk < ham < yuksek
    assert carpan(3.0, None) == 1.0


def test_xg_varsa_kullanir(lig):
    xgli = lig.assign(evxg=lig.evg * 0 + 3.0, depxg=lig.depg * 0 + 3.0)  # herkes 3 xG
    a0 = Atlas(xg=0).fit(xgli, SON).lambdalar("T0", "T9")
    a1 = Atlas(xg=1).fit(xgli, SON).lambdalar("T0", "T9")
    assert sum(a1) > sum(a0)


def test_kupa_iki_lig():
    import numpy as np
    import pandas as pd
    from tahmin.konsey import Ayarlar
    from tahmin.sheet import hafta_hesapla
    rng = np.random.default_rng(1)
    rows = []
    for lig, takim, ort in (("Premier League", "ABCDEFGH", 1.5), ("Super Lig", "KLMNOPRS", 1.3)):
        for d in pd.date_range("2026-01-01", periods=60, freq="3D"):
            e, f = rng.choice(list(takim), 2, replace=False)
            a, b = rng.poisson(ort * 1.1), rng.poisson(ort * 0.9)
            rows.append(dict(tarih=d, lig=lig, ev=e, dep=f, evg=a, depg=b, eviy=a // 2, depiy=b // 2))
    g = pd.DataFrame(rows)
    fx = pd.DataFrame([["10.12.2026", "21:00", "Şampiyonlar Ligi", "K", "A"]],
                      columns=["Tarih", "Saat", "Lig", "Ev Sahibi", "Deplasman"])
    t, _ = hafta_hesapla(g, fx, Ayarlar(), oranlar={})
    assert "kupa" in t.iloc[0]["T not"]
    assert 0 < float(t.iloc[0]["T MS 2.5 Ust"]) < 1


def test_neden_tutmadi():
    import pandas as pd
    from tahmin.konsey import Ayarlar
    from tahmin.rapor import neden_tutmadi
    rows = [dict(tarih="01.12.2026", lig="Bundesliga", pazar="KG Var", y=int(i < 3),
                 Atlas=0.6, Nabiz=0.5, Kivilcim=0.66) for i in range(10)]
    rows += [dict(tarih="02.12.2026", lig="Serie A", pazar="KG Var", y=int(i < 7),
                  Atlas=0.6, Nabiz=0.5, Kivilcim=0.66) for i in range(10)]
    out = neden_tutmadi(pd.DataFrame(rows), Ayarlar())
    assert out and out[0].startswith("Bundesliga · KG Var") and "3/10" in out[0]
    assert not any(o.startswith("Serie A ·") for o in out)


def test_tac_kurali_uzman_degistirir():
    import numpy as np
    import pandas as pd
    from tahmin.kalibrasyon import guncelle
    from tahmin.konsey import Ayarlar
    rng = np.random.default_rng(3)
    n = 120
    y = rng.integers(0, 2, n)
    # Nabız seçtiğinde (p>=.42) daha çok tutuyor; Brier'ler yakın
    nab = np.where(y == 1, rng.uniform(0.38, 0.5, n), rng.uniform(0.3, 0.44, n))
    atl = rng.uniform(0.3, 0.5, n)
    d = pd.DataFrame({"pazar": "IY 1.5 Ust", "y": y, "Atlas": atl, "Nabiz": nab, "Kivilcim": atl, "oran": np.nan})
    a = Ayarlar()
    a.uzman["IY 1.5 Ust"] = "Atlas"
    yeni, log = guncelle(d, a)
    assert yeni.uzman["IY 1.5 Ust"] == "Nabiz"


def test_sut_tabanli_xg(tmp_path):
    from tahmin.veri import csv_oku
    p = tmp_path / "E0_2627.csv"
    p.write_text("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,HTHG,HTAG,HS,AS,HST,AST\n"
                 "E0,01/09/2026,A,B,2,1,1,0,15,8,6,3\n", encoding="utf-8")
    d = csv_oku(p)
    assert abs(d.evxg.iloc[0] - (0.34 * 6 - 0.017 * 9)) < 1e-9
    assert abs(d.depxg.iloc[0] - (0.34 * 3 - 0.017 * 5)) < 1e-9


def test_sadece_uzman_esigi_korur():
    import numpy as np
    import pandas as pd
    from tahmin.kalibrasyon import guncelle
    from tahmin.konsey import Ayarlar
    rng = np.random.default_rng(5)
    n = 200
    y = rng.integers(0, 2, n)
    nab = np.where(y == 1, rng.uniform(0.4, 0.6, n), rng.uniform(0.3, 0.45, n))
    atl = rng.uniform(0.3, 0.6, n)
    d = pd.DataFrame({"pazar": "IY 1.5 Ust", "y": y, "Atlas": atl, "Nabiz": nab, "Kivilcim": atl, "oran": np.nan})
    a = Ayarlar()
    a.uzman["IY 1.5 Ust"] = "Atlas"
    yeni, _ = guncelle(d, a, esik_ayarla=False)
    assert yeni.uzman["IY 1.5 Ust"] == "Nabiz"
    assert yeni.esik["IY 1.5 Ust"] == a.esik["IY 1.5 Ust"]
