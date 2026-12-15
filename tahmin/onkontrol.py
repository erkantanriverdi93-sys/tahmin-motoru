"""Ön kontrol: motordan ayrı çalışan hata bulucu ve düzeltici.

Motor (ogren / hafta) çalışmadan önce girdileri denetler. Güvenli hataları
yerinde düzeltir, emin olamadıklarını düzeltmeden raporlar. Motorun koduna ve
Sheet'e dokunmaz; sadece motorun okuyacağı dosyaları onarır.

Denetlenenler:
  1. Veri klasörü (football-data CSV'leri): boş/bozuk/HTML dosya, eksik kolon,
     imkânsız skor (negatif, İY > MS, > 15 gol), aynı maçın iki kez yazılması,
     eski veri.
  2. Fikstür (hafta.csv): baştaki/sondaki boşluk, tarih biçimi (gg.aa.yyyy),
     saat biçimi (SS:DD), lig adı yazımı, takım adı yazımı (yakın ve tek eşleşme
     varsa football-data adına çevrilir), ev = deplasman, çift satır.
     Satır sayısı ve sırası ASLA değişmez (çıktı Hafta'ya satır satır yazılır).
  3. ayar.json: bozuk JSON, eksik pazar, bilinmeyen uzman adı, sınır dışı eşik,
     Türkçe karakterli pazar adı.
  4. denetim.json: sayı olmayan değer, ±0,40 sınırı dışı değer.
  5. ogrenme.json: okunamıyorsa kenara alınır (motor öğrenmesiz çalışır).

Sonuç seviyeleri: "duzeltildi", "uyari" (düzeltilmedi, motor çalışır),
"kritik" (motor çalışmamalı; çıkış kodu 2).
"""
from __future__ import annotations

import csv
import difflib
import io
import json
import re
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from .isimler import LIG_ESLE, _cekirdek, lig_esle, normalize, takim_esle
from .pazarlar import BASLANGIC_ESIK, BASLANGIC_UZMAN, MODELLER, PAZARLAR
from .veri import REPO_VERI

GEREKLI_KOLON = ["Div", "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]
MAX_GOL = 15
ESKI_GUN = 10            # sezon içinde son maç bundan eskiyse uyarı
ESIK_ARALIK = (0.02, 0.95)
DENETIM_SINIR = 0.40
FIKSTUR_BASLIK = ["Tarih", "Saat", "Lig", "Ev Sahibi", "Deplasman"]
# football-data'nın kısalttığı kelimeler (takım adı düzeltmesinde)
KISALTMA = {"manchester": "man", "wednesday": "weds", "atletico": "ath", "athletic": "ath",
            "nottingham": "nott m", "borussia": "", "olympique": "", "sporting": "sp"}
KUPA_KELIME = ("sampiyon", "avrupa", "konferans", "champions", "europa", "conference")


@dataclass
class Bulgu:
    seviye: str      # duzeltildi | uyari | kritik
    yer: str         # veri | fikstur | ayar | denetim | ogrenme
    mesaj: str


@dataclass
class Rapor:
    bulgular: list[Bulgu] = field(default_factory=list)

    def ekle(self, seviye: str, yer: str, mesaj: str) -> None:
        self.bulgular.append(Bulgu(seviye, yer, mesaj))

    @property
    def kritik(self) -> bool:
        return any(b.seviye == "kritik" for b in self.bulgular)

    def say(self, seviye: str) -> int:
        return sum(b.seviye == seviye for b in self.bulgular)

    def ozet(self) -> str:
        return (f"Ön kontrol: {self.say('duzeltildi')} düzeltildi, {self.say('uyari')} uyarı, "
                f"{self.say('kritik')} kritik" + (" -> MOTOR DURDURULDU" if self.kritik else ""))

    def satirlar(self) -> list[str]:
        isaret = {"duzeltildi": "✓", "uyari": "!", "kritik": "✗"}
        return [self.ozet()] + [f"{isaret[b.seviye]} [{b.yer}] {b.mesaj}" for b in self.bulgular]

    def sozluk(self) -> dict:
        return {"ozet": self.ozet(), "kritik": self.kritik, "bulgular": [asdict(b) for b in self.bulgular]}


# --- 1. veri klasörü -------------------------------------------------------------

def _csv_sorunu(yol: Path) -> str | None:
    """Dosya motorun okuyamayacağı durumdaysa nedenini döner."""
    if yol.stat().st_size == 0:
        return "boş dosya"
    bas = yol.read_bytes()[:200].lstrip().lower()
    if bas.startswith(b"<"):
        return "CSV yerine HTML (site hata sayfası)"
    try:
        df = pd.read_csv(yol, encoding="utf-8-sig", on_bad_lines="skip", nrows=5)
    except Exception as e:
        return f"okunamadı ({type(e).__name__})"
    eksik = [k for k in GEREKLI_KOLON if k not in df.columns]
    if eksik:
        return "eksik kolon: " + ", ".join(eksik)
    return None


def _skor_temizle(yol: Path, rapor: Rapor) -> pd.DataFrame | None:
    """İmkânsız skorları ve çift maçları dosyadan çıkarır; temiz tabloyu döner."""
    df = pd.read_csv(yol, encoding="utf-8-sig", on_bad_lines="skip")
    n0 = len(df)
    sayi = {c: pd.to_numeric(df[c], errors="coerce") for c in ("FTHG", "FTAG", "HTHG", "HTAG") if c in df.columns}
    oynanmis = df["HomeTeam"].notna() & df["AwayTeam"].notna() & sayi["FTHG"].notna() & sayi["FTAG"].notna()
    bozuk = oynanmis & ((sayi["FTHG"] < 0) | (sayi["FTAG"] < 0) | (sayi["FTHG"] > MAX_GOL) | (sayi["FTAG"] > MAX_GOL))
    if "HTHG" in sayi and "HTAG" in sayi:
        bozuk |= oynanmis & ((sayi["HTHG"] > sayi["FTHG"]) | (sayi["HTAG"] > sayi["FTAG"])
                             | (sayi["HTHG"] < 0) | (sayi["HTAG"] < 0))
    tarih = pd.to_datetime(df["Date"], dayfirst=True, format="mixed", errors="coerce")
    bozuk |= oynanmis & tarih.isna()
    df = df[~bozuk]
    cift = df.duplicated(subset=["Date", "HomeTeam", "AwayTeam"], keep="last")
    df = df[~cift]
    if bozuk.sum() or cift.sum():
        df.to_csv(yol, index=False, encoding="utf-8")
        rapor.ekle("duzeltildi", "veri",
                   f"{yol.name}: {int(bozuk.sum())} imkânsız skor/tarih, {int(cift.sum())} çift maç satırı çıkarıldı "
                   f"({n0} -> {len(df)})")
    return df


def veri_kontrol(klasor: Path, rapor: Rapor, bugun: pd.Timestamp | None = None) -> None:
    klasor = Path(klasor)
    bugun = bugun or pd.Timestamp.today().normalize()
    dosyalar = sorted(p for p in klasor.glob("*.csv") if p.name != "fixtures.csv") if klasor.exists() else []
    if not dosyalar:
        rapor.ekle("kritik", "veri", f"{klasor} içinde maç verisi yok (indir adımı çalışmamış)")
        return
    saglam = 0
    for yol in dosyalar:
        sorun = _csv_sorunu(yol)
        if sorun:
            yedek = REPO_VERI / yol.name
            if yedek.exists() and yedek.resolve() != yol.resolve() and _csv_sorunu(yedek) is None:
                shutil.copy(yedek, yol)
                rapor.ekle("duzeltildi", "veri", f"{yol.name}: {sorun}; repodaki yedek kopya kondu")
            else:
                kenar = klasor / "_bozuk"
                kenar.mkdir(exist_ok=True)
                shutil.move(str(yol), kenar / yol.name)
                rapor.ekle("uyari", "veri", f"{yol.name}: {sorun}; yedek yok, dosya kenara alındı (_bozuk/)")
                continue
        try:
            df = _skor_temizle(yol, rapor)
        except Exception as e:
            rapor.ekle("uyari", "veri", f"{yol.name}: skor denetimi yapılamadı ({type(e).__name__})")
            saglam += 1
            continue
        saglam += 1
        # Sezon içindeki dosyada son maç çok eskiyse veri güncellenmemiş olabilir
        if df is not None and len(df) and yol.stem.endswith(_aktif_sezon(bugun)):
            son = pd.to_datetime(df["Date"], dayfirst=True, format="mixed", errors="coerce").max()
            if pd.notna(son) and (bugun - son).days > ESKI_GUN and not _yaz_arasi(bugun):
                rapor.ekle("uyari", "veri", f"{yol.name}: son maç {son:%d.%m.%Y}, veri {(bugun - son).days} gündür güncellenmemiş")
    if saglam == 0:
        rapor.ekle("kritik", "veri", "okunabilir maç verisi kalmadı")


def _aktif_sezon(bugun: pd.Timestamp) -> str:
    y = bugun.year % 100
    return f"{y:02d}{y + 1:02d}" if bugun.month >= 7 else f"{y - 1:02d}{y:02d}"


def _yaz_arasi(bugun: pd.Timestamp) -> bool:
    return bugun.month in (6, 7) or (bugun.month == 8 and bugun.day < 20)


def _takimlar(klasor: Path) -> dict[str, list[str]]:
    """Lig adı -> o ligde oynamış football-data takım adları."""
    from .veri import hepsini_oku
    try:
        g = hepsini_oku(klasor)
    except Exception:
        return {}
    return {l: sorted(set(x.ev) | set(x.dep)) for l, x in g.groupby("lig")}


# --- 2. fikstür ----------------------------------------------------------------

def _tarih_duzelt(s: str) -> str | None:
    s = s.strip()
    if re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", s):
        return s
    for bicim in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%y", "%d/%m/%y", "%Y-%m-%d %H:%M:%S", "%d.%m.%Y %H:%M"):
        try:
            return pd.to_datetime(s, format=bicim).strftime("%d.%m.%Y")
        except (ValueError, TypeError):
            pass
    m = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", s)
    if m:
        try:
            return pd.Timestamp(int(m[3]), int(m[2]), int(m[1])).strftime("%d.%m.%Y")
        except ValueError:
            return None
    return None


def _saat_duzelt(s: str) -> str | None:
    s = s.strip()
    m = re.fullmatch(r"(\d{1,2})[:.h](\d{2})(?::\d{2})?", s)
    if not m:
        return None
    h, d = int(m[1]), int(m[2])
    return f"{h:02d}:{d:02d}" if h < 24 and d < 60 else None


def _kisa(s: str) -> set[str]:
    return {t for t in s.split() if len(t) <= 2}


def _lig_duzelt(ad: str) -> str | None:
    """Tanınmayan lig adına tek ve belirgin bir yakın eşleşme varsa doğru lig adını döner.
    Kısa parçalar (2, B, A gibi) birebir tutmalı: 'Serie B' Serie A'ya, 'Bundesliga 2' Bundesliga'ya çevrilmez."""
    n = normalize(ad)
    skor = sorted(((difflib.SequenceMatcher(None, n, normalize(k)).ratio(), k) for k in LIG_ESLE
                   if _kisa(normalize(k)) == _kisa(n)), reverse=True)
    if not skor:
        return None
    iyi = skor[0]
    farkli = [x for x in skor[1:] if LIG_ESLE[x[1]] != LIG_ESLE[iyi[1]]]
    if iyi[0] >= 0.75 and (not farkli or iyi[0] - farkli[0][0] >= 0.08):
        return LIG_ESLE[iyi[1]]
    return None


def _takim_duzelt(ad: str, adaylar: list[str]) -> tuple[str | None, list[str]]:
    """Eşleşmeyen takım için (güvenli düzeltme, öneriler). Düzeltme sadece tek ve belirgin adayda."""
    cek = {_cekirdek(normalize(a)): a for a in adaylar}
    n = _cekirdek(normalize(ad))
    for uzun, kisa in KISALTMA.items():
        n = re.sub(rf"\b{uzun}\b", kisa, n)
    n = re.sub(r"\s+", " ", n).strip()
    if n in cek:
        return cek[n], []
    skor = sorted(((difflib.SequenceMatcher(None, n, k).ratio(), v) for k, v in cek.items()), reverse=True)
    # içerme: "wolverhampton wanderers" -> "wolves" gibi değil ama "sheffield weds" -> "sheffield weds"
    icerme = [v for k, v in cek.items() if k and (k in n or n in k) and min(len(k), len(n)) >= 4]
    if len(icerme) == 1:
        return icerme[0], []
    if skor and skor[0][0] >= 0.75 and (len(skor) == 1 or skor[0][0] - skor[1][0] >= 0.1):
        return skor[0][1], []
    return None, [v for s, v in skor[:3] if s >= 0.5]


def fikstur_kontrol(yol: Path, rapor: Rapor, takimlar: dict[str, list[str]] | None = None) -> None:
    yol = Path(yol)
    if not yol.exists():
        rapor.ekle("kritik", "fikstur", f"{yol.name} yok")
        return
    ham = yol.read_text(encoding="utf-8-sig")
    rows = list(csv.reader(io.StringIO(ham)))
    baslik = None
    if rows and rows[0] and rows[0][0].strip().lower() == "tarih":
        baslik, rows = rows[0], rows[1:]
    if not rows:
        rapor.ekle("kritik", "fikstur", "fikstürde maç yok")
        return
    degisti = ham.startswith("﻿")
    gorulen: dict[tuple, int] = {}
    for i, r in enumerate(rows, start=2 if baslik else 1):
        if not any(c.strip() for c in r):
            rapor.ekle("uyari", "fikstur", f"satır {i}: boş satır (motor bu satırı atlar, Hafta hizası kayabilir)")
            continue
        if len(r) < 5:
            rapor.ekle("uyari", "fikstur", f"satır {i}: 5 kolondan az ({len(r)})")
            continue
        temiz = [c.strip() for c in r[:5]] + r[5:]
        temiz[3:5] = [re.sub(r"\s+", " ", c) for c in temiz[3:5]]
        if temiz != r:
            r[:] = temiz
            degisti = True
        tarih, saat, lig_ad, ev, dep = r[:5]
        t = _tarih_duzelt(tarih)
        if t is None:
            rapor.ekle("uyari", "fikstur", f"satır {i}: tarih okunamadı '{tarih}'")
        elif t != tarih:
            r[0] = t
            degisti = True
            rapor.ekle("duzeltildi", "fikstur", f"satır {i}: tarih '{tarih}' -> '{t}'")
        if saat:
            s = _saat_duzelt(saat)
            if s is None:
                rapor.ekle("uyari", "fikstur", f"satır {i}: saat okunamadı '{saat}'")
            elif s != saat:
                r[1] = s
                degisti = True
                rapor.ekle("duzeltildi", "fikstur", f"satır {i}: saat '{saat}' -> '{s}'")
        lig = lig_esle(lig_ad)
        if lig is None and not any(k in normalize(lig_ad) for k in KUPA_KELIME):
            yeni = _lig_duzelt(lig_ad)
            if yeni:
                r[2] = yeni
                lig = lig_esle(yeni)
                degisti = True
                rapor.ekle("duzeltildi", "fikstur", f"satır {i}: lig '{lig_ad}' -> '{yeni}'")
            elif normalize(lig_ad) not in ("sampiyonlar ligi", "avrupa ligi", "konferans ligi"):
                rapor.ekle("uyari", "fikstur", f"satır {i}: lig tanınmadı '{lig_ad}' (elle yönteme kalır)")
        if normalize(ev) == normalize(dep) and ev:
            rapor.ekle("uyari", "fikstur", f"satır {i}: ev ve deplasman aynı takım '{ev}'")
        anahtar = (r[0], normalize(ev), normalize(dep))
        if anahtar in gorulen:
            rapor.ekle("uyari", "fikstur", f"satır {i}: satır {gorulen[anahtar]} ile aynı maç (çift satır)")
        else:
            gorulen[anahtar] = i
        if lig and takimlar and lig in takimlar:
            for k, ad in ((3, ev), (4, dep)):
                if takim_esle(ad, takimlar[lig]):
                    continue
                yeni, oneriler = _takim_duzelt(ad, takimlar[lig])
                if yeni:
                    r[k] = yeni
                    degisti = True
                    rapor.ekle("duzeltildi", "fikstur", f"satır {i}: takım '{ad}' -> '{yeni}' ({lig})")
                else:
                    ek = f"; olası: {', '.join(oneriler)}" if oneriler else ""
                    rapor.ekle("uyari", "fikstur", f"satır {i}: takım eşleşmedi '{ad}' ({lig}){ek}")
    if degisti:
        out = io.StringIO()
        w = csv.writer(out, lineterminator="\n")
        w.writerow(baslik or FIKSTUR_BASLIK)
        w.writerows(rows)
        yol.write_text(out.getvalue(), encoding="utf-8")


# --- 3. ayar.json ---------------------------------------------------------------

def _pazar_adi(ad: str) -> str | None:
    n = normalize(ad).replace(" ", "")
    return next((p for p in PAZARLAR if normalize(p).replace(" ", "") == n), None)


def _esik_oku(e) -> float | None:
    if e is None or isinstance(e, bool):
        return None
    s = str(e).strip().replace(",", ".")
    try:
        f = float(s.rstrip("%"))
    except ValueError:
        return None
    return f / 100 if s.endswith("%") or 1 < f <= 100 else f


def ayar_kontrol(yol: Path, rapor: Rapor) -> None:
    yol = Path(yol)
    if not yol.exists():
        rapor.ekle("uyari", "ayar", f"{yol.name} yok; başlangıç uzman ve eşikleri kullanılacak")
        return
    try:
        d = json.loads(yol.read_text(encoding="utf-8-sig"))
        if not isinstance(d, dict):
            raise ValueError
    except Exception:
        yedek = yol.with_suffix(".bozuk.json")
        shutil.move(str(yol), yedek)
        rapor.ekle("uyari", "ayar", f"{yol.name} okunamadı, {yedek.name} olarak kenara alındı; başlangıç ayarları kullanılacak")
        return
    uzman_ham, esik_ham = d.get("uzman") or {}, d.get("esik") or {}
    uzman, esik, degisti = {}, {}, False
    for kaynak, hedef in ((uzman_ham, uzman), (esik_ham, esik)):
        for k, v in kaynak.items():
            p = _pazar_adi(str(k))
            if p is None:
                rapor.ekle("duzeltildi", "ayar", f"bilinmeyen pazar '{k}' çıkarıldı")
                degisti = True
                continue
            if p != k:
                rapor.ekle("duzeltildi", "ayar", f"pazar adı '{k}' -> '{p}'")
                degisti = True
            hedef[p] = v
    eksik = [p for p in PAZARLAR if p not in uzman and p not in esik]
    if eksik:
        rapor.ekle("duzeltildi", "ayar", "eksik pazarlar başlangıç uzman/eşiğiyle dolduruldu: " + ", ".join(eksik))
        for p in eksik:
            uzman[p], esik[p] = BASLANGIC_UZMAN[p], BASLANGIC_ESIK[p]
        degisti = True
    model_n = {normalize(m): m for m in MODELLER}
    model_n.update({"kivilcim": "Kivilcim", "nabiz": "Nabiz"})
    for p in PAZARLAR:
        u = uzman.get(p)
        m = model_n.get(normalize(str(u))) if u is not None else None
        if m is None:
            uzman[p] = BASLANGIC_UZMAN[p]
            rapor.ekle("duzeltildi", "ayar", f"{p}: uzman {'yok' if u is None else repr(u)} -> {BASLANGIC_UZMAN[p]}")
            degisti = True
        elif m != u:
            uzman[p] = m
            degisti = True
        e = esik.get(p)
        ef = _esik_oku(e)
        if ef is None or not (ESIK_ARALIK[0] <= ef <= ESIK_ARALIK[1]):
            esik[p] = BASLANGIC_ESIK[p]
            rapor.ekle("duzeltildi", "ayar", f"{p}: eşik {e!r} geçersiz -> {BASLANGIC_ESIK[p]}")
            degisti = True
        elif not isinstance(e, (int, float)) or ef != e:
            esik[p] = round(ef, 4)
            rapor.ekle("duzeltildi", "ayar", f"{p}: eşik {e!r} -> {round(ef, 4)}")
            degisti = True
    if degisti:
        yol.write_text(json.dumps({"uzman": uzman, "esik": esik}, ensure_ascii=False, indent=1), encoding="utf-8")


# --- 4. denetim.json ------------------------------------------------------------

def denetim_kontrol(yol: Path, rapor: Rapor) -> None:
    yol = Path(yol)
    if not yol.exists():
        return
    try:
        d = json.loads(yol.read_text(encoding="utf-8-sig"))
        duz = d.get("duzeltme", {}) if isinstance(d, dict) else None
        if not isinstance(duz, dict):
            raise ValueError
    except Exception:
        yol.write_text(json.dumps({"duzeltme": {}}), encoding="utf-8")
        rapor.ekle("duzeltildi", "denetim", f"{yol.name} okunamadı; düzeltmesiz devam ({{\"duzeltme\": {{}}}})")
        return
    temiz, degisti = {}, False
    for k, v in duz.items():
        parca = str(k).split("|")
        if len(parca) != 3 or parca[0] not in MODELLER:
            rapor.ekle("duzeltildi", "denetim", f"geçersiz anahtar '{k}' çıkarıldı")
            degisti = True
            continue
        try:
            f = float(str(v).replace(",", "."))
        except ValueError:
            rapor.ekle("duzeltildi", "denetim", f"'{k}': sayı değil ({v!r}), çıkarıldı")
            degisti = True
            continue
        if abs(f) > DENETIM_SINIR:
            rapor.ekle("duzeltildi", "denetim", f"'{k}': {f} sınır dışı -> {DENETIM_SINIR if f > 0 else -DENETIM_SINIR}")
            f = max(-DENETIM_SINIR, min(DENETIM_SINIR, f))
            degisti = True
        if f != v:
            degisti = True
        temiz[k] = f
    if degisti:
        d["duzeltme"] = temiz
        yol.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


# --- 5. ogrenme.json ------------------------------------------------------------

def ogrenme_kontrol(yol: Path, rapor: Rapor) -> None:
    yol = Path(yol)
    if not yol.exists():
        return
    try:
        from .ogrenme import yukle
        yukle(yol)
    except Exception as e:
        yedek = yol.with_suffix(".bozuk.json")
        shutil.move(str(yol), yedek)
        rapor.ekle("duzeltildi", "ogrenme",
                   f"{yol.name} okunamadı ({type(e).__name__}); kenara alındı, motor öğrenmesiz çalışacak")


# --- hepsi -----------------------------------------------------------------------

def kontrol(veri: Path | None = None, fikstur: Path | None = None, ayarlar: Path | None = None,
            denetim: Path | None = None, ogrenme: Path | None = None,
            bugun: pd.Timestamp | None = None) -> Rapor:
    rapor = Rapor()
    takimlar = None
    if veri:
        veri_kontrol(veri, rapor, bugun)
        if fikstur and not rapor.kritik:
            takimlar = _takimlar(veri)
    if fikstur:
        fikstur_kontrol(fikstur, rapor, takimlar)
    if ayarlar:
        ayar_kontrol(ayarlar, rapor)
    if denetim:
        denetim_kontrol(denetim, rapor)
    if ogrenme:
        ogrenme_kontrol(ogrenme, rapor)
    return rapor
