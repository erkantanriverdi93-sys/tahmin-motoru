"""Pazarlar, başlangıç eşikleri ve uzman atamaları (proje kurallarından)."""

PAZARLAR = [
    "KG Var", "KG Yok", "IY 1.5 Ust", "IY 2.5 Ust",
    "MS 2.5 Ust", "MS 3.5 Ust", "MS 4.5 Ust", "MS 5.5 Ust", "MS 6.5 Ust",
]

# Sheet Hafta sekmesindeki sütun sırası (KG Yok sheet'te yok, KG Var'dan türetilir)
HAFTA_PAZARLAR = [p for p in PAZARLAR if p != "KG Yok"]

BASLANGIC_ESIK = {
    "KG Var": 0.58, "KG Yok": 0.58,
    "IY 1.5 Ust": 0.42, "IY 2.5 Ust": 0.18,
    "MS 2.5 Ust": 0.60, "MS 3.5 Ust": 0.40, "MS 4.5 Ust": 0.24,
    "MS 5.5 Ust": 0.12, "MS 6.5 Ust": 0.06,
}

BASLANGIC_UZMAN = {
    "KG Var": "Kivilcim", "KG Yok": "Kivilcim",
    "IY 1.5 Ust": "Nabiz", "IY 2.5 Ust": "Nabiz",
    "MS 2.5 Ust": "Atlas", "MS 3.5 Ust": "Atlas",
    "MS 4.5 Ust": "Nabiz", "MS 5.5 Ust": "Nabiz", "MS 6.5 Ust": "Nabiz",
}

MODELLER = ["Atlas", "Nabiz", "Kivilcim"]

# football-data.co.uk lig kodları -> projedeki lig adları (ŞL/AL/KL bu kaynakta yok)
LIGLER = {
    "T1": "Super Lig", "E0": "Premier League", "E1": "Championship",
    "D1": "Bundesliga", "D2": "2. Bundesliga", "SP1": "La Liga",
    "I1": "Serie A", "F1": "Ligue 1", "N1": "Eredivisie",
    "B1": "Belcika", "P1": "Portekiz",
}


def tamamla(olas: dict) -> dict:
    """Model çıktısına KG Yok ekler."""
    o = dict(olas)
    o["KG Yok"] = 1.0 - o["KG Var"]
    return o
