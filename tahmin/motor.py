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

    def tahmin(self, ev: str, dep: str, p_piyasa: float | None = None, w: float | None = None) -> dict:
        """p_piyasa: marjı çıkarılmış MS 2.5 Üst olasılığı (varsa sistemler piyasaya doğru çekilir)."""
        from .piyasa import AGIRLIK, carpan
        out = {}
        for ad, m in self.modeller.items():
            t = m.tahmin(ev, dep)
            if t and p_piyasa is not None:
                t = m.tahmin(ev, dep, carpan(sum(t["_xg"]), p_piyasa, AGIRLIK if w is None else w))
            out[ad] = tamamla({k: v for k, v in t.items() if not k.startswith("_")}) if t else None
        return out
