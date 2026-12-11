"""Sheet'teki takım/lig adlarını football-data.co.uk adlarına eşler."""
import difflib
import re
import unicodedata

LIG_ESLE = {
    "super lig": "Super Lig", "premier league": "Premier League", "championship": "Championship",
    "bundesliga": "Bundesliga", "2. bundesliga": "2. Bundesliga", "la liga": "La Liga",
    "serie a": "Serie A", "ligue 1": "Ligue 1", "eredivisie": "Eredivisie",
    "belcika pro league": "Belcika", "belcika": "Belcika", "portekiz liga": "Portekiz",
    "portekiz": "Portekiz",
}

# Elle eşlemeler (normalize edilmiş Sheet adı -> football-data adı)
TAKMA = {
    "bayern munih": "Bayern Munich", "b dortmund": "Dortmund", "b leverkusen": "Leverkusen",
    "bayer leverkusen": "Leverkusen", "e frankfurt": "Ein Frankfurt", "mgladbach": "M'gladbach",
    "koln": "FC Koln", "man city": "Man City", "man united": "Man United",
    "not forest": "Nott'm Forest", "atl madrid": "Ath Madrid", "ath bilbao": "Ath Bilbao",
    "r sociedad": "Sociedad", "real sociedad": "Sociedad", "r santander": "Santander",
    "real betis": "Betis", "psg": "Paris SG", "marsilya": "Marseille",
    "c rizespor": "Rizespor", "basaksehir": "Buyuksehyr", "genclerbirligi": "Genclerbirligi",
    "fenerbahce": "Fenerbahce", "besiktas": "Besiktas", "eyupspor": "Eyupspor",
    "kasimpasa": "Kasimpasa", "standard liege": "Standard", "union sg": "St. Gilloise",
    "oh leuven": "Oud-Heverlee Leuven", "club brugge": "Club Brugge", "cercle brugge": "Cercle Brugge",
    "fc utrecht": "Utrecht", "psv": "PSV Eindhoven", "ado den haag": "Den Haag",
    "sc cambuur": "Cambuur", "go ahead eagles": "Go Ahead Eagles",
    "milan": "Milan", "ac milan": "Milan", "inter": "Inter",
    "aj auxerre": "Auxerre", "greuther furth": "Greuther Furth", "st pauli": "St Pauli",
    "darmstadt 98": "Darmstadt", "hannover 96": "Hannover", "nurnberg": "Nurnberg",
    "eintracht braunschweig": "Braunschweig", "karlsruher sc": "Karlsruhe",
    "arminia bielefeld": "Bielefeld", "dynamo dresden": "Dresden", "energie cottbus": "Cottbus",
    "osnabruck": "Osnabruck", "hertha bsc": "Hertha", "schalke 04": "Schalke 04",
    "wolverhampton": "Wolves", "sheffield united": "Sheffield United", "qpr": "QPR",
    "west brom": "West Brom", "ipswich town": "Ipswich", "leeds united": "Leeds",
    "stoke city": "Stoke", "cardiff city": "Cardiff", "lincoln city": "Lincoln",
    "norwich city": "Norwich", "hull city": "Hull", "derby county": "Derby",
    "amed sk": "Amedspor", "amedspor": "Amedspor", "viseu": "Academico Viseu",
    "nec nijmegen": "Nijmegen", "nec": "Nijmegen", "braga": "Sp Braga", "sporting braga": "Sp Braga",
    "porto": "Porto", "fc porto": "Porto", "for sittard": "For Sittard", "fortuna sittard": "For Sittard",
    "leipzig": "RB Leipzig", "rayo vallecano": "Vallecano", "pec zwolle": "Zwolle",
    "zulte waregem": "Waregem", "la louviere": "RAAL La Louviere", "paris fc": "Paris FC", "deportivo": "La Coruna", "celta vigo": "Celta",
    "sporting": "Sp Lisbon", "sporting lizbon": "Sp Lisbon", "sporting cp": "Sp Lisbon",
    "vitoria guimaraes": "Guimaraes", "fatih karagumruk": "Karagumruk",
}

_TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def normalize(ad: str) -> str:
    s = ad.translate(_TR)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def _cekirdek(s: str) -> str:
    return re.sub(r"\b(fc|fk|sk|sc|ac|as|cf|afc|cd|ud|rc|club|spor kulubu)\b", "", s).strip()


def lig_esle(ad: str) -> str | None:
    return {normalize(k): v for k, v in LIG_ESLE.items()}.get(normalize(ad))


def takim_esle(ad: str, adaylar: list[str]) -> str | None:
    """adaylar: o ligdeki football-data takım adları."""
    n = normalize(ad)
    if n in TAKMA and TAKMA[n] in adaylar:
        return TAKMA[n]
    tablo = {normalize(a): a for a in adaylar}
    if n in tablo:
        return tablo[n]
    cek = {_cekirdek(k): v for k, v in tablo.items()}
    if _cekirdek(n) in cek:
        return cek[_cekirdek(n)]
    m = difflib.get_close_matches(_cekirdek(n), list(cek), n=1, cutoff=0.85)
    return cek[m[0]] if m else None
