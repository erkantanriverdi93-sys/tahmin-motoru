import json

import pandas as pd

from tahmin.onkontrol import _lig_duzelt, kontrol

BUGUN = pd.Timestamp("2026-12-15")


def _veri(klasor, satirlar=None):
    klasor.mkdir()
    satirlar = satirlar or [
        ("E0", "10/12/2026", "Arsenal", "Chelsea", 2, 1, 1, 0),
        ("E0", "11/12/2026", "Man City", "Brighton", 3, 0, 2, 0),
        ("E0", "12/12/2026", "Sheffield United", "Leeds", 1, 1, 0, 1),
        ("E0", "12/12/2026", "Sheffield Weds", "Wolves", 0, 0, 0, 0),
    ]
    df = pd.DataFrame(satirlar, columns=["Div", "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HTHG", "HTAG"])
    df.to_csv(klasor / "E0_2627.csv", index=False)
    return klasor


def _fikstur(yol, satirlar):
    yol.write_text("Tarih,Saat,Lig,Ev Sahibi,Deplasman\n" + "\n".join(",".join(r) for r in satirlar) + "\n")
    return yol


def _satirlar(yol):
    return [l.split(",") for l in yol.read_text().strip().splitlines()[1:]]


def test_veri_yoksa_kritik(tmp_path):
    r = kontrol(veri=tmp_path / "yok", bugun=BUGUN)
    assert r.kritik


def test_imkansiz_skor_ve_cift_mac_cikarilir(tmp_path):
    v = _veri(tmp_path / "d", [
        ("E0", "10/12/2026", "Arsenal", "Chelsea", 2, 1, 1, 0),
        ("E0", "10/12/2026", "Arsenal", "Chelsea", 2, 1, 1, 0),   # çift
        ("E0", "11/12/2026", "Man City", "Brighton", 1, 0, 3, 0),  # İY > MS
        ("E0", "12/12/2026", "Leeds", "Wolves", 1, 1, 0, 1),
    ])
    r = kontrol(veri=v, bugun=BUGUN)
    assert not r.kritik and r.say("duzeltildi") == 1
    assert len(pd.read_csv(v / "E0_2627.csv")) == 2


def test_html_dosya_yedeksiz_kenara_alinir(tmp_path):
    v = _veri(tmp_path / "d")
    (v / "X9_2627.csv").write_text("<html>hata</html>")
    r = kontrol(veri=v, bugun=BUGUN)
    assert not (v / "X9_2627.csv").exists() and (v / "_bozuk" / "X9_2627.csv").exists()
    assert not r.kritik


def test_eski_veri_uyarisi(tmp_path):
    v = _veri(tmp_path / "d")
    r = kontrol(veri=v, bugun=pd.Timestamp("2027-01-20"))
    assert any("güncellenmemiş" in b.mesaj for b in r.bulgular if b.seviye == "uyari")


def test_fikstur_duzeltmeleri_satir_sirasini_korur(tmp_path):
    v = _veri(tmp_path / "d")
    f = _fikstur(tmp_path / "h.csv", [
        ("2026-12-19", "16.00", "Premier Lig", " Arsenal ", "Chelsea"),
        ("19.12.2026", "18:00", "Premier League", "Sheffield", "Leeds"),
        ("19.12.2026", "20:00", "Premier League", "Manchester City", "Brightonn"),
        ("19.12.2026", "20:00", "Sampiyonlar Ligi", "Galatasaray", "Arsenal"),
    ])
    r = kontrol(veri=v, fikstur=f, bugun=BUGUN)
    s = _satirlar(f)
    assert len(s) == 4
    assert s[0] == ["19.12.2026", "16:00", "Premier League", "Arsenal", "Chelsea"]
    assert s[1][3] == "Sheffield"            # iki aday: düzeltilmez, uyarılır
    assert s[2][3] == "Man City" and s[2][4] == "Brightonn"   # motorun kendi eşleşmesi yeterli
    assert s[3][2] == "Sampiyonlar Ligi"     # kupa adına dokunulmaz
    assert any("Sheffield" in b.mesaj and b.seviye == "uyari" for b in r.bulgular)


def test_lig_adi_guvenli_duzeltme():
    assert _lig_duzelt("Bundesligaa") == "Bundesliga"
    assert _lig_duzelt("Süper Lig") == "Super Lig"
    assert _lig_duzelt("Serie B") is None
    assert _lig_duzelt("Ligue 2") is None


def test_ayar_onarimi(tmp_path):
    a = tmp_path / "ayar.json"
    a.write_text(json.dumps({"uzman": {"KG Var": "kıvılcım", "İY 1.5 Üst": "Nabiz", "MS 2.5 Ust": "Bilmem"},
                             "esik": {"KG Var": "58%", "MS 2.5 Ust": "0,60", "MS 3.5 Ust": 150}}))
    kontrol(ayarlar=a)
    d = json.loads(a.read_text())
    assert d["uzman"]["KG Var"] == "Kivilcim" and d["uzman"]["IY 1.5 Ust"] == "Nabiz"
    assert d["uzman"]["MS 2.5 Ust"] == "Atlas"
    assert d["esik"]["KG Var"] == 0.58 and d["esik"]["MS 2.5 Ust"] == 0.6
    assert d["esik"]["MS 3.5 Ust"] == 0.40   # 150 -> 1.5 sınır dışı, başlangıç
    assert len(d["uzman"]) == len(d["esik"]) == 9


def test_bozuk_ayar_kenara_alinir(tmp_path):
    a = tmp_path / "ayar.json"
    a.write_text("{bozuk")
    r = kontrol(ayarlar=a)
    assert not a.exists() and not r.kritik


def test_denetim_sinirlari(tmp_path):
    d = tmp_path / "denetim.json"
    d.write_text(json.dumps({"duzeltme": {"Atlas|MS 2.5 Ust|*": 0.9, "Xyz|a|b": 0.1, "Nabiz|KG Var|*": "abc",
                                          "Kivilcim|KG Var|*": "-0,1"}}))
    kontrol(denetim=d)
    assert json.loads(d.read_text())["duzeltme"] == {"Atlas|MS 2.5 Ust|*": 0.4, "Kivilcim|KG Var|*": -0.1}


def test_temiz_girdide_bulgu_yok(tmp_path):
    v = _veri(tmp_path / "d")
    f = _fikstur(tmp_path / "h.csv", [("19.12.2026", "16:00", "Premier League", "Arsenal", "Chelsea")])
    once = f.read_text()
    r = kontrol(veri=v, fikstur=f, bugun=BUGUN)
    assert r.bulgular == [] and f.read_text() == once
