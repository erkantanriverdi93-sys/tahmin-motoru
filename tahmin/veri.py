"""football-data.co.uk CSV'lerini ortak maç tablosuna çevirir."""
from pathlib import Path

import pandas as pd

from .pazarlar import LIGLER

URL = "https://www.football-data.co.uk/mmz4281/{sezon}/{kod}.csv"

KOLONLAR = {
    "HomeTeam": "ev", "AwayTeam": "dep",
    "FTHG": "evg", "FTAG": "depg", "HTHG": "eviy", "HTAG": "depiy",
}


def indir(klasor: Path, sezonlar: list[str], kodlar: list[str] | None = None) -> None:
    import urllib.request
    klasor.mkdir(parents=True, exist_ok=True)
    for s in sezonlar:
        for k in kodlar or list(LIGLER):
            hedef = klasor / f"{k}_{s}.csv"
            with urllib.request.urlopen(URL.format(sezon=s, kod=k)) as r:
                hedef.write_bytes(r.read())


def _oran(df: pd.DataFrame, adaylar: list[str]) -> pd.Series:
    out = pd.Series(float("nan"), index=df.index)
    for a in adaylar:
        if a in df.columns:
            out = out.fillna(pd.to_numeric(df[a], errors="coerce"))
    return out


def csv_oku(yol: Path) -> pd.DataFrame:
    df = pd.read_csv(yol, encoding="utf-8-sig", on_bad_lines="skip")
    df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])
    out = df[list(KOLONLAR)].rename(columns=KOLONLAR)
    out["tarih"] = pd.to_datetime(df["Date"], dayfirst=True, format="mixed")
    out["lig"] = LIGLER.get(str(df["Div"].iloc[0]), str(df["Div"].iloc[0]))
    out["ust25_oran"] = _oran(df, ["Avg>2.5", "BbAv>2.5", "B365>2.5"])
    out["alt25_oran"] = _oran(df, ["Avg<2.5", "BbAv<2.5", "B365<2.5"])
    out["ust25_kapanis"] = _oran(df, ["AvgC>2.5", "B365C>2.5"])
    for c in ("evg", "depg", "eviy", "depiy"):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    return out.dropna(subset=["evg", "depg"])


def hepsini_oku(klasor: Path) -> pd.DataFrame:
    parcalar = [csv_oku(p) for p in sorted(Path(klasor).glob("*.csv")) if p.stat().st_size > 0]
    df = pd.concat(parcalar, ignore_index=True)
    return df.sort_values(["tarih", "lig", "ev"]).reset_index(drop=True)
