"""football-data.co.uk CSV'lerini ortak maç tablosuna çevirir."""
from pathlib import Path

import pandas as pd

from .pazarlar import LIGLER

URL = "https://www.football-data.co.uk/mmz4281/{sezon}/{kod}.csv"

KOLONLAR = {
    "HomeTeam": "ev", "AwayTeam": "dep",
    "FTHG": "evg", "FTAG": "depg", "HTHG": "eviy", "HTAG": "depiy",
}


SUT_ISABETLI, SUT_ISABETSIZ = 0.34, -0.017
REPO_VERI = Path(__file__).resolve().parent.parent / "veri"  # GitHub Action'ın güncellediği kopya


def indir(klasor: Path, sezonlar: list[str], kodlar: list[str] | None = None) -> None:
    """football-data.co.uk'tan indirir; site erişilemezse repodaki veri/ kopyasını kullanır."""
    import shutil
    import urllib.request
    klasor.mkdir(parents=True, exist_ok=True)
    for s in sezonlar:
        for k in kodlar or list(LIGLER):
            hedef = klasor / f"{k}_{s}.csv"
            try:
                with urllib.request.urlopen(URL.format(sezon=s, kod=k), timeout=30) as r:
                    hedef.write_bytes(r.read())
            except Exception as e:
                yedek = REPO_VERI / f"{k}_{s}.csv"
                if not yedek.exists():
                    raise
                shutil.copy(yedek, hedef)
                print(f"{k}_{s}: site erişilemedi ({type(e).__name__}), repo kopyası kullanıldı")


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
    out["evxg"] = _oran(df, ["HxG"])
    out["depxg"] = _oran(df, ["AxG"])
    # xG yoksa şut tabanlı tahmin (isabetli şut 0.34, isabetsiz şut −0.017 gol; 11 lig 18.456 takım-maç regresyonu).
    # Backtest 11.2024–12.2026: MS 2.5 Üst Brier Atlas .2513 → .2467, uzman isabeti %61,5 → %64,4.
    if {"HS", "HST", "AS", "AST"} <= set(df.columns):
        for xg, s, st in (("evxg", "HS", "HST"), ("depxg", "AS", "AST")):
            n, i = pd.to_numeric(df[s], errors="coerce"), pd.to_numeric(df[st], errors="coerce")
            out[xg] = out[xg].fillna((SUT_ISABETLI * i + SUT_ISABETSIZ * (n - i)).clip(lower=0))
    for c in ("evg", "depg", "eviy", "depiy"):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    return out.dropna(subset=["evg", "depg"])


def hepsini_oku(klasor: Path) -> pd.DataFrame:
    parcalar = [csv_oku(p) for p in sorted(Path(klasor).glob("*.csv")) if p.stat().st_size > 0]
    df = pd.concat(parcalar, ignore_index=True)
    return df.sort_values(["tarih", "lig", "ev"]).reset_index(drop=True)


FIKSTUR_URL = "https://www.football-data.co.uk/fixtures.csv"


def fikstur_oranlari(yol: Path | None = None) -> dict:
    """Önümüzdeki maçların piyasa oranları: {(tarih 'gg.aa.yyyy', ev, dep): (üst2.5, alt2.5)}.
    yol yoksa football-data.co.uk/fixtures.csv indirilir."""
    import io
    import urllib.request
    if yol and Path(yol).exists():
        ham = Path(yol).read_bytes()
    else:
        try:
            with urllib.request.urlopen(FIKSTUR_URL, timeout=30) as r:
                ham = r.read()
        except Exception:
            ham = (REPO_VERI / "fixtures.csv").read_bytes()
    df = pd.read_csv(io.BytesIO(ham), encoding="utf-8-sig", on_bad_lines="skip")
    out = {}
    ust, alt = _oran(df, ["Avg>2.5", "B365>2.5"]), _oran(df, ["Avg<2.5", "B365<2.5"])
    tarih = pd.to_datetime(df["Date"], dayfirst=True, format="mixed")
    for t, e, d, u, a in zip(tarih, df.HomeTeam, df.AwayTeam, ust, alt):
        out[(t.strftime("%d.%m.%Y"), e, d)] = (u, a)
    return out
