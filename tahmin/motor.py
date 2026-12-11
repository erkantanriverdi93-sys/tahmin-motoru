"""Üç modeli bir arada çalıştırır."""
import pandas as pd

from .atlas import Atlas
from .kivilcim import Kivilcim
from .nabiz import Nabiz
from .pazarlar import tamamla


class Motor:
    def __init__(self, ayar: dict | None = None):
        """ayar: {"Atlas": {"xi": ..}, "Nabiz": {"son_n": ..}, "Kivilcim": {"gun": ..}} (lig bazında öğrenilir)."""
        a = ayar or {}
        self.modeller = {"Atlas": Atlas(**a.get("Atlas", {})), "Nabiz": Nabiz(**a.get("Nabiz", {})),
                         "Kivilcim": Kivilcim(**a.get("Kivilcim", {}))}

    def fit(self, lig_gecmisi: pd.DataFrame, tarih: pd.Timestamp) -> "Motor":
        for m in self.modeller.values():
            m.fit(lig_gecmisi, tarih)
        return self

    def tahmin(self, ev: str, dep: str) -> dict:
        out = {}
        for ad, m in self.modeller.items():
            t = m.tahmin(ev, dep)
            out[ad] = tamamla({k: v for k, v in t.items() if not k.startswith("_")}) if t else None
        return out
